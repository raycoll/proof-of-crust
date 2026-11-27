//! TLS admission and the two receipt routes for the local illustrated show.
use crate::Result;
use rustls::{
    CertificateError, DigitallySignedStruct, DistinguishedName, Error, RootCertStore, ServerConfig,
    ServerConnection, SignatureScheme, StreamOwned,
    client::danger::HandshakeSignatureValid,
    pki_types::{
        CertificateDer, CertificateRevocationListDer, PrivateKeyDer, UnixTime, pem::PemObject,
    },
    server::{
        WebPkiClientVerifier,
        danger::{ClientCertVerified, ClientCertVerifier},
    },
};
use serde::Deserialize;
use std::{
    fs,
    io::{self, BufRead, BufReader, Read, Write},
    net::{TcpListener, TcpStream},
    path::Path,
    sync::Arc,
    thread,
    time::Duration,
};

#[derive(Debug, Deserialize)]
enum Match {
    #[serde(rename = "exact")]
    Exact,
    #[serde(rename = "prefix")]
    Prefix,
}
#[derive(Debug, Deserialize)]
#[serde(rename_all = "PascalCase")]
struct Rule {
    field: String,
    action: String,
    match_type: Match,
    value: String,
}

fn parts(uri: &str) -> Option<(&str, &str)> {
    // Story rules use absolute SPIFFE URIs with an authority and a path.
    let start = uri.find("://")? + 3;
    let path = uri[start..].find('/')? + start;
    Some(uri.split_at(path))
}

impl Rule {
    fn admits(&self, uri: &str) -> bool {
        let (Some((host, path)), Some((authority, expected))) = (parts(uri), parts(&self.value))
        else {
            return false;
        };
        host.eq_ignore_ascii_case(authority)
            && match self.match_type {
                Match::Exact => path == expected,
                Match::Prefix => path.starts_with(expected),
            }
    }
}

#[derive(Debug)]
struct Admission {
    chain: Arc<dyn ClientCertVerifier>,
    rules: Vec<Rule>,
}

impl ClientCertVerifier for Admission {
    fn root_hint_subjects(&self) -> &[DistinguishedName] {
        self.chain.root_hint_subjects()
    }
    fn verify_client_cert(
        &self,
        leaf: &CertificateDer<'_>,
        chain: &[CertificateDer<'_>],
        now: UnixTime,
    ) -> std::result::Result<ClientCertVerified, Error> {
        let valid = self.chain.verify_client_cert(leaf, chain, now)?;
        let cert = webpki::EndEntityCert::try_from(leaf)
            .map_err(|_| Error::InvalidCertificate(CertificateError::BadEncoding))?;
        if !cert
            .valid_uri_names()
            .any(|uri| self.rules.iter().any(|r| r.admits(uri)))
        {
            return Err(Error::InvalidCertificate(
                CertificateError::ApplicationVerificationFailure,
            ));
        }
        Ok(valid)
    }
    fn verify_tls12_signature(
        &self,
        msg: &[u8],
        cert: &CertificateDer<'_>,
        sig: &DigitallySignedStruct,
    ) -> std::result::Result<HandshakeSignatureValid, Error> {
        self.chain.verify_tls12_signature(msg, cert, sig)
    }
    fn verify_tls13_signature(
        &self,
        msg: &[u8],
        cert: &CertificateDer<'_>,
        sig: &DigitallySignedStruct,
    ) -> std::result::Result<HandshakeSignatureValid, Error> {
        self.chain.verify_tls13_signature(msg, cert, sig)
    }
    fn supported_verify_schemes(&self) -> Vec<SignatureScheme> {
        self.chain.supported_verify_schemes()
    }
}

fn respond(socket: TcpStream, config: Arc<ServerConfig>, door: &str) -> Result<()> {
    socket.set_read_timeout(Some(Duration::from_secs(3)))?;
    socket.set_write_timeout(Some(Duration::from_secs(3)))?;
    let mut tls = StreamOwned::new(ServerConnection::new(config)?, socket);
    while tls.conn.is_handshaking() {
        tls.conn.complete_io(&mut tls.sock)?;
    }
    let mut input = BufReader::new((&mut tls).take(8192));
    let mut request = String::new();
    input.read_line(&mut request)?;
    let mut line = String::new();
    loop {
        line.clear();
        if input.read_line(&mut line)? == 0 {
            return Err("Incomplete HTTP request".into());
        }
        if line == "\r\n" {
            break;
        }
    }
    let (status, body) = match (door, request.trim_end()) {
        ("kitchen", "GET /pies HTTP/1.0") => ("200 OK", "KITCHEN | mince pies on the cooling rack"),
        ("shopcounter", "GET /string HTTP/1.0") => {
            ("200 OK", "SHOPCOUNTER | one spool of red string")
        }
        ("kitchen", "GET /string HTTP/1.0") => ("404 Not Found", "No string in the kitchen."),
        _ => ("404 Not Found", "Unknown route."),
    };
    write!(
        tls,
        "HTTP/1.0 {status}\r\nContent-Length: {}\r\n\r\n{body}\n",
        body.len() + 1
    )?;
    tls.conn.send_close_notify();
    tls.flush()?;
    Ok(())
}

fn listen(dir: &Path, door: &'static str, verifier: Arc<dyn ClientCertVerifier>) -> Result<u16> {
    let config = ServerConfig::builder_with_protocol_versions(&[&rustls::version::TLS13])
        .with_client_cert_verifier(verifier)
        .with_single_cert(
            vec![CertificateDer::from_pem_file(
                dir.join(format!("{door}.pem")),
            )?],
            PrivateKeyDer::from_pem_file(dir.join(format!("{door}.key")))?,
        )?;
    let config = Arc::new(config);
    let listener = TcpListener::bind(("127.0.0.1", 0))?;
    let port = listener.local_addr()?.port();
    thread::spawn(move || {
        for stream in listener.incoming().map_while(|r| r.ok()) {
            if let Err(e) = respond(stream, config.clone(), door) {
                eprintln!("{door} listener: {e}");
            }
        }
    });
    Ok(port)
}

pub fn serve(scene: &str) -> Result<()> {
    #[derive(Deserialize)]
    struct Scene {
        id: String,
        #[serde(default)]
        filtered: bool,
        #[serde(default)]
        revoked: bool,
    }
    #[derive(Deserialize)]
    struct Book {
        scenes: Vec<Scene>,
        kitchen_filters: Vec<Rule>,
    }
    let book: Book = serde_json::from_slice(&fs::read("lab/story.json")?)?;
    let scene = book
        .scenes
        .iter()
        .find(|s| s.id == scene)
        .ok_or("Unknown story scene")?;
    let dir = Path::new(".lab/story/pki");
    let mut roots = RootCertStore::empty();
    for ca in CertificateDer::pem_file_iter(dir.join("shared.pem"))? {
        roots.add(ca?)?
    }
    let mut verifier = WebPkiClientVerifier::builder(Arc::new(roots));
    if scene.revoked {
        let crls = ["bakery.crl.pem", "orchard.crl.pem"]
            .map(|name| CertificateRevocationListDer::from_pem_file(dir.join(name)))
            .into_iter()
            .collect::<std::result::Result<Vec<_>, _>>()?;
        verifier = verifier
            .with_crls(crls)
            .only_check_end_entity_revocation()
            .enforce_revocation_expiration();
    }
    let chain = verifier.build()?;
    let shopcounter = listen(dir, "shopcounter", chain.clone())?;
    let kitchen_verifier: Arc<dyn ClientCertVerifier> = if scene.filtered {
        if book.kitchen_filters.is_empty()
            || book
                .kitchen_filters
                .iter()
                .any(|r| r.action != "accept" || r.field != "san-uri" || parts(&r.value).is_none())
        {
            return Err("Invalid kitchen identity filters".into());
        }
        Arc::new(Admission {
            chain,
            rules: book.kitchen_filters,
        })
    } else {
        chain
    };
    let kitchen = listen(dir, "kitchen", kitchen_verifier)?;
    println!(
        "{}",
        serde_json::json!({"shopcounter":shopcounter,"kitchen":kitchen})
    );
    io::stdout().flush()?;
    io::copy(&mut io::stdin(), &mut io::sink())?;
    Ok(())
}
