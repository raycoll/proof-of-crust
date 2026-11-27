use std::{
    fs,
    path::{Path, PathBuf},
    process::{Command, Output},
};

fn fixture() -> tempfile::TempDir {
    let tmp = tempfile::tempdir().unwrap();
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    for relative in [
        "scripts/pki",
        "scripts/probe",
        "scripts/shared-kitchen",
        "lab/local.py",
        "lab/scenes.json",
        "lab/story.json",
    ] {
        let dest = tmp.path().join(relative);
        fs::create_dir_all(dest.parent().unwrap()).unwrap();
        fs::copy(root.join(relative), dest).unwrap();
    }
    tmp
}
fn call(dir: &Path, args: &[&str]) -> Output {
    Command::new(env!("CARGO_BIN_EXE_piepass"))
        .current_dir(dir)
        .args(args)
        .output()
        .unwrap()
}
fn pass(dir: &Path, args: &[&str]) -> String {
    let out = call(dir, args);
    assert!(
        out.status.success(),
        "{args:?}: {}",
        String::from_utf8_lossy(&out.stderr)
    );
    String::from_utf8(out.stdout).unwrap()
}
fn reject(dir: &Path, args: &[&str], reason: &str) {
    let out = call(dir, args);
    let transcript = format!(
        "{}{}",
        String::from_utf8_lossy(&out.stdout),
        String::from_utf8_lossy(&out.stderr)
    );
    assert!(
        !out.status.success() && transcript.contains(reason),
        "{args:?}: {transcript}"
    );
}
#[test]
fn freshly_issued_credentials_and_crls_use_the_lab_profile() {
    let tmp = fixture();
    let state = tmp.path();
    let run_pki = |action: &str| {
        let result = Command::new("bash")
            .current_dir(state)
            .args(["scripts/pki", action])
            .env("PIEPASS_STATE", state)
            .output()
            .unwrap();
        assert!(
            result.status.success(),
            "{}",
            String::from_utf8_lossy(&result.stderr)
        );
    };
    for action in ["init-story", "cookie", "revoke"] {
        run_pki(action);
    }
    let inspect = |kind: &str, file: &str| {
        let result = Command::new("openssl")
            .current_dir(state.join("pki"))
            .args([kind, "-in", file, "-text", "-noout"])
            .output()
            .unwrap();
        assert!(result.status.success(), "failed to parse {file}");
        String::from_utf8(result.stdout).unwrap()
    };
    for (file, usage) in [
        ("server/ca.pem", "Certificate Sign, CRL Sign"),
        ("bakery/ca.pem", "Certificate Sign, CRL Sign"),
        ("orchard/ca.pem", "Certificate Sign, CRL Sign"),
        ("cookie-guest/cookies/ca.pem", "Certificate Sign, CRL Sign"),
        ("kitchen.pem", "TLS Web Server Authentication"),
        ("shopcounter.pem", "TLS Web Server Authentication"),
        ("apple.pem", "TLS Web Client Authentication"),
        ("spruce.pem", "TLS Web Client Authentication"),
        ("ribbon.pem", "TLS Web Client Authentication"),
        ("cart.pem", "TLS Web Client Authentication"),
        ("cookie-guest/turtle.pem", "TLS Web Client Authentication"),
    ] {
        let cert = inspect("x509", file);
        assert!(cert.contains("ASN1 OID: secp384r1"), "{file} curve");
        assert!(
            cert.contains("Signature Algorithm: ecdsa-with-SHA384"),
            "{file} signature"
        );
        assert!(
            cert.lines().any(|line| line.trim() == usage),
            "{file} usage"
        );
        if !file.ends_with("/ca.pem") {
            assert!(
                cert.lines().any(|line| line.trim() == "Digital Signature"),
                "{file} key usage"
            );
        }
    }
    fn key_identifier<'a>(text: &'a str, extension: &str) -> &'a str {
        let mut lines = text.lines().map(str::trim);
        lines
            .find(|&line| line == extension)
            .unwrap_or_else(|| panic!("missing {extension}"));
        let id = lines.next().expect("missing key identifier value");
        let id = id.strip_prefix("keyid:").unwrap_or(id);
        assert!(
            !id.is_empty()
                && id.split(':').all(|octet| {
                    octet.len() == 2 && octet.bytes().all(|byte| byte.is_ascii_hexdigit())
                })
        );
        id
    }
    for (issuer, entries) in [
        ("bakery", "Key Compromise"),
        ("orchard", "No Revoked Certificates."),
    ] {
        let crl = inspect("crl", &format!("{issuer}.crl.pem"));
        let ca = inspect("x509", &format!("{issuer}/ca.pem"));
        assert!(
            crl.contains("Signature Algorithm: ecdsa-with-SHA384"),
            "{issuer} CRL signature"
        );
        assert!(crl.contains(entries), "{issuer} CRL entries");
        assert_eq!(
            key_identifier(&crl, "X509v3 Authority Key Identifier:"),
            key_identifier(&ca, "X509v3 Subject Key Identifier:"),
            "{issuer} CRL must identify its signing CA"
        );
    }
    // A presenter may next sign a CRL from a CA created by the earlier lab.
    let config_path = state.join("pki/bakery/ca.cnf");
    let current = fs::read_to_string(&config_path).unwrap();
    let (base, _) = current.split_once("[crl_ext]").unwrap();
    let earlier = base.replace("crl_extensions = crl_ext\n", "");
    fs::write(&config_path, &earlier).unwrap();
    run_pki("revoke");
    assert_eq!(fs::read_to_string(config_path).unwrap(), earlier);
    assert_eq!(
        key_identifier(
            &inspect("crl", "bakery.crl.pem"),
            "X509v3 Authority Key Identifier:"
        ),
        key_identifier(
            &inspect("x509", "bakery/ca.pem"),
            "X509v3 Subject Key Identifier:"
        )
    );
}

#[test]
fn isolated_recall_then_full_rehearsal_preserves_the_badges() {
    let tmp = fixture();
    let dir = tmp.path();
    let first = pass(dir, &["scene", "recall"]);
    let before = first.find("Pincher → Kitchen   KITCHEN").unwrap();
    let after = first.find("CertificateRevoked").unwrap();
    assert!(before < after && first[after..].contains("Fern → Kitchen   KITCHEN"));
    let pem = dir.join(".lab/local/pki/apple.pem");
    let credential = fs::read(&pem).unwrap();
    pass(dir, &["pki", "init"]);
    let pip = pass(dir, &["badge", "pip"]);
    let pincher = pass(dir, &["badge", "pincher"]);
    let cart = pass(dir, &["badge", "cart"]);
    let subject = pip
        .lines()
        .find(|line| line.starts_with("subject="))
        .unwrap();
    assert!(subject.contains("pip-oven") && cart.lines().any(|line| line == subject));
    assert_eq!(
        pip.lines().skip(1).collect::<Vec<_>>(),
        pincher.lines().skip(1).collect::<Vec<_>>()
    );
    let show = pass(dir, &["rehearse"]);
    assert!(
        show.contains("Cart → Hatch   HATCH")
            && show.contains("Till → Hatch   local identity filter")
    );
    assert_eq!(credential, fs::read(pem).unwrap());
    pass(dir, &["knock", "fern", "kitchen"]);
    reject(dir, &["knock", "pincher", "kitchen"], "CertificateRevoked");
    reject(dir, &["scene", "typo"], "Unknown scene");
}
#[test]
fn broken_receipt_or_server_trust_cannot_pass_as_a_policy_denial() {
    let tmp = fixture();
    let dir = tmp.path();
    pass(dir, &["scene", "early-shift"]);
    reject(dir, &["knock", "fern", "kitchen"], "local identity filter");
    let server = dir.join("lab/local.py");
    let original = fs::read_to_string(&server).unwrap();
    fs::write(
        &server,
        original.replace("mince pies on the cooling rack", "wrong counter"),
    )
    .unwrap();
    reject(dir, &["scene", "early-shift"], "wrong receipt");
    fs::write(
        &server,
        original
            .replace("f\"{door}.pem\"", "\"hatch.pem\"")
            .replace("f\"{door}.key\"", "\"hatch.key\""),
    )
    .unwrap();
    reject(dir, &["knock", "pip", "kitchen"], "NotValidForName");
    fs::write(&server, original).unwrap();
    let pki: PathBuf = dir.join(".lab/local/pki");
    fs::copy(pki.join("bakery/ca.pem"), pki.join("server/ca.pem")).unwrap();
    reject(
        dir,
        &["knock", "fern", "kitchen"],
        "Expired, legacy or incomplete PKI",
    );
}

#[test]
fn recall_needs_the_revocation_alert_and_a_healthy_control() {
    let tmp = fixture();
    let dir = tmp.path();
    pass(dir, &["scene", "recall"]);
    let server = dir.join("lab/local.py");
    let original = fs::read_to_string(&server).unwrap();
    // A filter refuses the Pincher after the handshake while Fern still succeeds.
    let wrong = original.replace("if revoked:", "if False:").replace(
        "receipt = {",
        "if revoked and cert['serialNumber'] == '1000': accepted = False\n            receipt = {",
    );
    fs::write(&server, wrong).unwrap();
    reject(dir, &["scene", "recall"], "Expected Revoked");
    fs::write(
        &server,
        original.replace(
            "receipt = {",
            "if revoked: accepted = False\n            receipt = {",
        ),
    )
    .unwrap();
    reject(dir, &["scene", "recall"], "healthy control Fern failed");
}

#[test]
fn expired_badges_stop_the_rehearsal_before_a_knock() {
    let tmp = fixture();
    let dir = tmp.path();
    // Backdate the fixture leaves at issuance, keeping the CAs valid.
    let script = dir.join("scripts/pki");
    let original = fs::read_to_string(&script).unwrap();
    fs::write(
        &script,
        original.replace(
            "openssl ca -batch -notext",
            "openssl ca -startdate 200101000000Z -enddate 200102000000Z -batch -notext",
        ),
    )
    .unwrap();
    pass(dir, &["pki", "init"]);
    reject(dir, &["scene", "opening"], "certificate has expired");
}

#[test]
fn raw_probes_show_server_names_and_preserve_alerts() {
    let tmp = fixture();
    let dir = tmp.path();
    let kitchen = pass(dir, &["probe", "opening", "pip", "kitchen"]);
    assert!(kitchen.contains("GET /pies") && kitchen.contains("KITCHEN | mince pies"));
    assert!(kitchen.contains("-CAfile server/ca.pem"));
    let hatch = pass(dir, &["probe", "delivery", "cart", "hatch"]);
    assert!(hatch.contains("GET /deliveries"));
    assert!(
        hatch.contains("-verify_hostname hatch.bakery")
            && hatch.contains("HATCH | apples received")
    );
    reject(
        dir,
        &["probe", "opening", "visitor", "kitchen"],
        "certificate required",
    );
}

#[test]
fn two_doors_share_the_recall_and_preserve_the_original_credentials() {
    let tmp = fixture();
    let dir = tmp.path();
    let one_scene = pass(dir, &["story", "recall"]);
    assert_eq!(one_scene.matches("SSL alert number 44").count(), 2);
    let pki = dir.join(".lab/story/pki");
    let pip = fs::read(pki.join("apple.pem")).unwrap();
    let bundle = fs::read(pki.join("shared.pem")).unwrap();
    let door_ca_path = pki.join("proof-of-crust/doors/ca.pem");
    let door_ca = fs::read(&door_ca_path).unwrap();
    assert_eq!(door_ca, fs::read(pki.join("server/ca.pem")).unwrap());
    assert!(!String::from_utf8_lossy(&bundle).contains(String::from_utf8_lossy(&door_ca).as_ref()));
    // An existing story fixture gets the public CA path on its next rehearsal.
    fs::remove_file(&door_ca_path).unwrap();
    let kitchen_key = fs::read(pki.join("kitchen.key")).unwrap();
    let main_show = pass(dir, &["story"]);
    assert!(!main_show.contains("turtle") && !pki.join("cookie-guest").exists());
    assert!(main_show.contains("-CAfile proof-of-crust/doors/ca.pem"));
    assert_eq!(
        main_show.matches("-tls1_3").count(),
        main_show.matches("openssl s_client").count()
    );
    assert_eq!(door_ca, fs::read(&door_ca_path).unwrap());
    assert_eq!(kitchen_key, fs::read(pki.join("kitchen.key")).unwrap());
    for expected in [
        "subject=CN=apple-cart",
        "URI:spiffe://orchard/fair/apple-cart",
        "HTTP/1.0 404 Not Found\nNo string in the kitchen.",
        "SSL alert number 49",
        "HTTP/1.0 200 OK\nSHOPCOUNTER | one spool of red string",
        "HTTP/1.0 200 OK\nKITCHEN | mince pies on the cooling rack",
        "pincher offers apple.pem",
    ] {
        assert!(main_show.contains(expected));
    }
    let encore = pass(dir, &["story", "turtle"]);
    assert!(encore.contains("cookie-guest/turtle.pem: OK"));
    assert!(encore.contains("SSL alert number 48"));
    assert_eq!(bundle, fs::read(pki.join("shared.pem")).unwrap());
    assert_eq!(pip, fs::read(pki.join("apple.pem")).unwrap());
    // A client that offers only TLS 1.2 must fail before the shop can issue a receipt.
    let probe = dir.join("scripts/probe");
    let original_probe = fs::read_to_string(&probe).unwrap();
    fs::write(&probe, original_probe.replace("-tls1_3", "-tls1_2")).unwrap();
    reject(dir, &["story", "opening"], "SSL alert number 70");
    fs::write(probe, original_probe).unwrap();
    // Fault-inject the expected healthy receipt and the client verification name.
    let runner = dir.join("scripts/shared-kitchen");
    let original = fs::read_to_string(&runner).unwrap();
    fs::write(
        &runner,
        original.replace("mince pies on the cooling rack", "wrong receipt"),
    )
    .unwrap();
    reject(
        dir,
        &["story", "recall"],
        "Inconclusive: healthy control failed for fern",
    );
    fs::write(
        &runner,
        original.replace("f\"{door}.bakery\", ACTORS", "\"kitchen.bakery\", ACTORS"),
    )
    .unwrap();
    reject(dir, &["story", "turtle"], "hostname mismatch");
}
