use crate::{
    Result,
    actors::{self, Actor, Door, Endpoint, Verdict},
    pki,
};
use rustls::AlertDescription;
use serde::Deserialize;
use std::{
    io::{BufRead, BufReader},
    path::Path,
    process::{Child, Command, Stdio},
    thread,
    time::Duration,
};
#[derive(Clone, Copy, Debug, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum Expected {
    Receipt,
    Filter,
    Issuer,
    NoBadge,
    Revoked,
}
impl Expected {
    fn matches(self, verdict: &Verdict, local: bool) -> bool {
        match (self, verdict) {
            (Self::Receipt, Verdict::Receipt) | (Self::Filter, Verdict::Filter) => true,
            (Self::Receipt, _) => false,
            (Self::Filter, Verdict::PeerAlert(AlertDescription::AccessDenied)) if !local => true,
            (Self::Issuer, Verdict::PeerAlert(AlertDescription::UnknownCA))
            | (Self::NoBadge, Verdict::PeerAlert(AlertDescription::CertificateRequired))
            | (Self::Revoked, Verdict::PeerAlert(AlertDescription::CertificateRevoked)) => true,
            _ => false,
        }
    }
}
#[derive(Deserialize)]
pub struct Scene {
    pub id: String,
    title: String,
    kitchen: Option<Filter>,
    hatch: Option<Filter>,
    pub probes: Vec<(Actor, Door, Expected)>,
    #[serde(default)]
    pub revoked: bool,
}
#[derive(Deserialize)]
#[serde(rename_all = "PascalCase")]
struct Filter {
    field: String,
    match_type: String,
    value: String,
}
impl Filter {
    fn show(&self, door: &str) {
        println!(
            "{door} rule · {} {} {}",
            self.field, self.match_type, self.value
        );
    }
}
pub struct Book(pub Vec<Scene>);
impl Book {
    pub fn load() -> Result<Self> {
        Ok(Self(serde_json::from_slice(&std::fs::read(
            "lab/scenes.json",
        )?)?))
    }
    pub fn get(&self, id: &str) -> Result<&Scene> {
        self.0.iter().find(|s| s.id == id).ok_or_else(|| {
            format!(
                "Unknown scene {id}. Choose opening, early-shift, oven-crew, recall, or delivery."
            )
            .into()
        })
    }
    pub fn local(&self, state: &Path, scene: &Scene) -> Result<()> {
        scene.introduce(state)?;
        if scene.id == "recall" {
            let before = Local::start(state, self.get("oven-crew")?)?;
            baseline(state, &before.endpoint)?;
        }
        if scene.revoked {
            pki::operate(state, "revoke")?;
        }
        let server = Local::start(state, scene)?;
        scene.check(state, &server.endpoint)?;
        pki::save(&state.join("scene"), &scene.id)
    }
}
pub fn baseline(state: &Path, ep: &Endpoint) -> Result<()> {
    println!("Before the recall · the Pincher holds Pip's original badge.");
    pki::badge(state, Actor::Pincher)?;
    for actor in [Actor::Pincher, Actor::Fern] {
        expect(state, ep, actor, Door::Kitchen, Expected::Receipt)?;
    }
    Ok(())
}
fn expect(state: &Path, ep: &Endpoint, actor: Actor, door: Door, expected: Expected) -> Result<()> {
    let verdict = actors::knock(state, ep, actor, door)?;
    if expected.matches(&verdict, ep.local) {
        return Ok(());
    }
    if matches!(expected, Expected::Receipt) {
        return Err(format!("Inconclusive: healthy control {actor:?} failed at {door:?}.").into());
    }
    if verdict.accepted() {
        return Err(format!("Unexpected access: {actor:?} received a {door:?} receipt.").into());
    }
    Err(format!("Unexpected refusal at {door:?} for {actor:?}. Expected {expected:?}.").into())
}
fn wait_for_opening_control(state: &Path, ep: &Endpoint) -> Result<()> {
    const ATTEMPTS: usize = 7;
    for attempt in 1..ATTEMPTS {
        match expect(state, ep, Actor::Pip, Door::Kitchen, Expected::Receipt) {
            Err(error)
                if error
                    .downcast_ref::<actors::TransportFailure>()
                    .is_some_and(actors::TransportFailure::retryable) =>
            {
                eprintln!("Opening Bell readiness attempt {attempt}: {error}. Retrying in 30s.");
                thread::sleep(Duration::from_secs(30));
            }
            outcome => return outcome,
        }
    }
    expect(state, ep, Actor::Pip, Door::Kitchen, Expected::Receipt)
}
impl Scene {
    pub fn introduce(&self, state: &Path) -> Result<()> {
        println!("\n{} · {}", self.id, self.title);
        if let Some(rule) = &self.kitchen {
            rule.show("Kitchen");
        } else {
            println!("Kitchen rule · bakery CA, all eligible bakery badges");
        }
        if let Some(rule) = &self.hatch {
            rule.show("Hatch");
        }
        if self.id == "opening" {
            pki::badge(state, Actor::Pip)?;
            pki::badge(state, Actor::Cart)?;
        }
        if self.id == "oven-crew" {
            pki::compare_bakers(state)?;
        }
        Ok(())
    }
    pub fn check(&self, state: &Path, ep: &Endpoint) -> Result<()> {
        let mut errors = Vec::new();
        let mut probes = self.probes.as_slice();
        if self.id == "opening" && !ep.local {
            wait_for_opening_control(state, ep)?;
            // The opening catalog starts with Pip, whose exact receipt was
            // already checked by the readiness probe.
            if let Some(((Actor::Pip, Door::Kitchen, Expected::Receipt), rest)) =
                probes.split_first()
            {
                probes = rest;
            }
        }
        for &(actor, door, receipt) in probes {
            if let Err(error) = expect(state, ep, actor, door, receipt) {
                errors.push(format!("{actor:?} at {door:?}: {error}"));
            }
        }
        if errors.is_empty() {
            Ok(())
        } else {
            Err(errors.join("\n").into())
        }
    }
}
pub struct Local {
    child: Child,
    pub endpoint: Endpoint,
}
impl Local {
    pub fn start(state: &Path, scene: &Scene) -> Result<Self> {
        let mut child = Command::new("python3")
            .arg("lab/local.py")
            .arg(state.join("pki"))
            .arg(&scene.id)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()?;
        let mut line = String::new();
        BufReader::new(child.stdout.take().ok_or("Missing server pipe")?).read_line(&mut line)?;
        #[derive(Deserialize)]
        struct Ports {
            kitchen: u16,
            hatch: Option<u16>,
        }
        let ports: Ports = match serde_json::from_str(&line) {
            Ok(ports) => ports,
            Err(_) => {
                drop(child.stdin.take());
                child.wait()?;
                return Err(
                    "Local TLS server failed to open. Check the PKI and Python SSL installation."
                        .into(),
                );
            }
        };
        Ok(Self {
            child,
            endpoint: Endpoint {
                host: "127.0.0.1".into(),
                kitchen: ports.kitchen,
                hatch: ports.hatch,
                local: true,
            },
        })
    }
}
impl Drop for Local {
    fn drop(&mut self) {
        drop(self.child.stdin.take());
        let _ = self.child.wait();
    }
}
