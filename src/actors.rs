use crate::Result;
use clap::ValueEnum;
use rustls::{
    AlertDescription, ClientConfig, ClientConnection, RootCertStore, StreamOwned,
    pki_types::{CertificateDer, PrivateKeyDer, pem::PemObject},
};
use serde::Deserialize;
use std::{
    io::{self, BufRead, BufReader, Read, Write},
    net::{TcpStream, ToSocketAddrs},
    path::Path,
    sync::Arc,
    time::Duration,
};
#[derive(Clone, Copy, Debug, Deserialize, ValueEnum)]
#[serde(rename_all = "lowercase")]
pub enum Actor {
    Pip,
    Fern,
    Ribbon,
    Cart,
    Till,
    Visitor,
    Pincher,
}
impl Actor {
    pub fn stem(self) -> Option<&'static str> {
        match self {
            Self::Pip | Self::Pincher => Some("apple"),
            Self::Fern => Some("spruce"),
            Self::Ribbon => Some("ribbon"),
            Self::Cart => Some("cart"),
            Self::Till => Some("till"),
            Self::Visitor => None,
        }
    }
}
#[derive(Clone, Copy, Debug, Deserialize, ValueEnum)]
#[serde(rename_all = "lowercase")]
pub enum Door {
    Kitchen,
    Hatch,
}
impl Door {
    pub fn hostname(self) -> &'static str {
        match self {
            Self::Kitchen => "kitchen.bakery",
            Self::Hatch => "hatch.bakery",
        }
    }
    fn path(self) -> &'static str {
        match self {
            Self::Kitchen => "/pies",
            Self::Hatch => "/deliveries",
        }
    }
    fn receipt(self) -> &'static str {
        match self {
            Self::Kitchen => "KITCHEN | mince pies on the cooling rack",
            Self::Hatch => "HATCH | apples received for the next bake",
        }
    }
}
pub struct Endpoint {
    pub host: String,
    pub kitchen: u16,
    pub hatch: Option<u16>,
    pub local: bool,
}
impl Endpoint {
    pub fn port(&self, door: Door) -> Result<u16> {
        match door {
            Door::Kitchen => Ok(self.kitchen),
            Door::Hatch => self
                .hatch
                .ok_or_else(|| "The delivery hatch has not opened yet.".into()),
        }
    }
}
pub enum Verdict {
    Receipt,
    Filter,
    PeerAlert(AlertDescription),
}
impl Verdict {
    pub fn accepted(&self) -> bool {
        matches!(self, Self::Receipt)
    }
}
#[derive(Debug)]
pub struct TransportFailure {
    context: String,
    error: io::Error,
}
impl TransportFailure {
    pub fn retryable(&self) -> bool {
        matches!(
            self.error.kind(),
            io::ErrorKind::TimedOut
                | io::ErrorKind::WouldBlock
                | io::ErrorKind::ConnectionRefused
                | io::ErrorKind::ConnectionReset
                | io::ErrorKind::UnexpectedEof
        )
    }
}
impl std::fmt::Display for TransportFailure {
    fn fmt(&self, fmt: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(fmt, "{} ({})", self.context, self.error)
    }
}
impl std::error::Error for TransportFailure {
    fn source(&self) -> Option<&(dyn std::error::Error + 'static)> {
        Some(&self.error)
    }
}

pub fn knock(state: &Path, target: &Endpoint, actor: Actor, door: Door) -> Result<Verdict> {
    let port = target.port(door)?;
    let mut roots = RootCertStore::empty();
    roots.add(CertificateDer::from_pem_file(
        state.join("pki/server/ca.pem"),
    )?)?;
    let builder = ClientConfig::builder().with_root_certificates(roots);
    let cfg = if let Some(stem) = actor.stem() {
        builder.with_client_auth_cert(
            vec![CertificateDer::from_pem_file(
                state.join(format!("pki/{stem}.pem")),
            )?],
            PrivateKeyDer::from_pem_file(state.join(format!("pki/{stem}.key")))?,
        )?
    } else {
        builder.with_no_client_auth()
    };
    let addr = (target.host.as_str(), port)
        .to_socket_addrs()?
        .next()
        .ok_or("Door has no resolved address")?;
    let mut socket =
        TcpStream::connect_timeout(&addr, Duration::from_secs(4)).map_err(|error| {
            TransportFailure {
                context: format!("Inconclusive TCP connection to {}", door.hostname()),
                error,
            }
        })?;
    socket.set_read_timeout(Some(Duration::from_secs(8)))?;
    socket.set_write_timeout(Some(Duration::from_secs(8)))?;
    socket.set_nodelay(true)?;
    let mut tls = ClientConnection::new(Arc::new(cfg), door.hostname().try_into()?)?;
    let connected = (|| {
        while tls.is_handshaking() {
            tls.complete_io(&mut socket)?;
        }
        Ok::<_, io::Error>(())
    })();
    let phase = if connected.is_ok() {
        "HTTP receipt"
    } else {
        "TLS handshake"
    };
    let response = connected
        .and_then(|()| exchange(StreamOwned::new(tls, socket), door.hostname(), door.path()));
    let (verdict, note) = match response {
        Ok((200, body)) if body == format!("{}\n", door.receipt()) => {
            (Verdict::Receipt, door.receipt().to_owned())
        }
        Ok((403, body)) if target.local && body == "local identity filter\n" => {
            (Verdict::Filter, "local identity filter · HTTP 403".into())
        }
        Ok((code, _)) => {
            return Err(format!("Unexpected HTTP {code} or wrong receipt at {door:?}").into());
        }
        Err(err) => match err
            .get_ref()
            .and_then(|e| e.downcast_ref::<rustls::Error>())
        {
            Some(rustls::Error::AlertReceived(
                alert @ (AlertDescription::UnknownCA
                | AlertDescription::CertificateRequired
                | AlertDescription::CertificateRevoked
                | AlertDescription::BadCertificate
                | AlertDescription::CertificateUnknown
                | AlertDescription::AccessDenied),
            )) => (
                Verdict::PeerAlert(*alert),
                format!("peer TLS alert · {alert:?}"),
            ),
            Some(rustls::Error::InvalidCertificate(reason)) => {
                return Err(format!(
                    "Server certificate verification failed for {}: {reason:?}",
                    door.hostname()
                )
                .into());
            }
            _ => {
                return Err(TransportFailure {
                    context: format!(
                        "{actor:?} at {door:?}: inconclusive connection during {phase}"
                    ),
                    error: err,
                }
                .into());
            }
        },
    };
    println!("{actor:?} → {door:?}   {note}");
    Ok(verdict)
}

// The lab's two receipt servers send a fixed-length HTTP response. Reading its
// declared length also works with servers that close TCP without close_notify.
fn exchange(
    mut stream: impl Read + Write,
    hostname: &str,
    path: &str,
) -> io::Result<(u16, String)> {
    let request = format!("GET {path} HTTP/1.0\r\nHost: {hostname}\r\nConnection: close\r\n\r\n");
    stream.write_all(request.as_bytes())?;
    stream.flush()?;
    let mut reader = BufReader::new(stream.take(16384));
    let mut status = String::new();
    reader.read_line(&mut status)?;
    let invalid = || io::Error::new(io::ErrorKind::InvalidData, "invalid receipt response");
    let code = status
        .split_whitespace()
        .nth(1)
        .and_then(|v| v.parse().ok())
        .ok_or_else(invalid)?;
    let mut length = None;
    loop {
        let mut header = String::new();
        if reader.read_line(&mut header)? == 0 {
            return Err(invalid());
        }
        if header == "\r\n" {
            break;
        }
        if let Some((key, value)) = header.split_once(':')
            && key.eq_ignore_ascii_case("content-length")
        {
            length = value.trim().parse::<usize>().ok();
        }
    }
    let mut body = vec![0; length.filter(|n| *n <= 4096).ok_or_else(invalid)?];
    reader.read_exact(&mut body)?;
    Ok((code, String::from_utf8(body).map_err(|_| invalid())?))
}
