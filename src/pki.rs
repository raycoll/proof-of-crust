use crate::{Result, actors::Actor, checked};
use std::{fs, io::Write, path::Path, process::Command};

pub fn ensure(state: &Path) -> Result<()> {
    if state.join("pki").is_dir() {
        return validate(state);
    }
    operate(state, "init")
}
pub fn validate(state: &Path) -> Result<()> {
    let check = Command::new("bash")
        .args(["scripts/pki", "check"])
        .env("PIEPASS_STATE", state)
        .output()?;
    if !check.status.success() {
        return Err(format!("Expired, legacy or incomplete PKI in {}. Preserve this run privately. For local rehearsal move .lab/local aside and rerun pki init. For AWS retain the run for teardown.\n{}", state.display(), String::from_utf8_lossy(&check.stderr)).into());
    }
    Ok(())
}
pub fn operate(state: &Path, action: &str) -> Result<()> {
    let output = Command::new("bash")
        .args(["scripts/pki", action])
        .env("PIEPASS_STATE", state)
        .output()?;
    if !output.status.success() {
        return Err(String::from_utf8_lossy(&output.stderr).into_owned().into());
    }
    println!(
        "{}",
        if action == "init" {
            "Issued the bakery, orchard, and server badges."
        } else {
            "Signed the bakery recall list for Pip's serial."
        }
    );
    if action == "revoke" {
        print!("{}", String::from_utf8(output.stdout)?);
    }
    Ok(())
}
pub fn badge(state: &Path, actor: Actor) -> Result<()> {
    let stem = actor.stem().ok_or("The visitor carries no badge.")?;
    println!("{actor:?}");
    checked(
        Command::new("openssl")
            .args(["x509", "-in"])
            .arg(state.join(format!("pki/{stem}.pem")))
            .args([
                "-noout",
                "-subject",
                "-issuer",
                "-serial",
                "-ext",
                "subjectAltName",
            ]),
    )
}
pub fn compare_bakers(state: &Path) -> Result<()> {
    println!("Badge  Subject        Serial   URI SAN");
    for actor in [Actor::Pip, Actor::Fern] {
        let stem = actor.stem().expect("bakers carry badges");
        let out = Command::new("openssl")
            .args([
                "x509",
                "-noout",
                "-nameopt",
                "RFC2253",
                "-subject",
                "-serial",
                "-ext",
                "subjectAltName",
                "-in",
            ])
            .arg(state.join(format!("pki/{stem}.pem")))
            .output()?;
        if !out.status.success() {
            return Err("Could not read the baker's certificate.".into());
        }
        let details = String::from_utf8(out.stdout)?;
        let field = |prefix: &str| {
            details
                .lines()
                .find_map(|line| line.trim().strip_prefix(prefix))
        };
        let subject = field("subject=").ok_or("Missing baker subject")?;
        let serial = field("serial=").ok_or("Missing baker serial")?;
        let uri = field("URI:").ok_or("Missing baker URI")?;
        println!(
            "{:<6} {subject:<14} {serial:<8} {uri}",
            format!("{actor:?}")
        );
    }
    Ok(())
}
pub fn save(path: &Path, value: &str) -> Result<()> {
    let mut temp = tempfile::NamedTempFile::new_in(path.parent().ok_or("No state directory")?)?;
    temp.write_all(value.as_bytes())?;
    temp.as_file().sync_all()?;
    temp.persist(path)?;
    Ok(())
}
pub fn saved(path: &Path) -> Result<Option<String>> {
    match fs::read_to_string(path) {
        Ok(value) => Ok(Some(value.trim().to_string())),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(None),
        Err(e) => Err(e.into()),
    }
}
