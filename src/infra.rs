use crate::{
    Result,
    actors::{self, Actor, Door, Endpoint, Verdict},
    checked, pki,
    scenes::{self, Book, Scene},
};
use clap::Subcommand;
use serde::{Deserialize, Serialize};
use std::{fs, net::Ipv4Addr, path::Path, process::Command};

const STATE: &str = ".lab/aws";
#[derive(Subcommand)]
pub enum Infra {
    /// Write CloudFormation stacks and ELBv2 listener inputs, offline.
    Synth {
        #[arg(default_value = "delivery")]
        scene: String,
    },
    /// Synthesize the two-door Proof of Crust story, offline.
    SynthStory {
        #[arg(default_value = "opening")]
        scene: String,
    },
    /// Provision the base fair in the selected AWS sandbox (billable).
    Up {
        #[arg(long)]
        region: String,
        #[arg(long)]
        visitor_cidr: String,
    },
    /// Remove this run's sandbox resources.
    Down,
}
#[derive(Serialize, Deserialize)]
struct Run {
    fair: String,
    region: String,
    account: String,
    cidr: String,
    #[serde(default)]
    expires_at: String,
}
fn run_path() -> &'static Path {
    Path::new(STATE)
}
fn config() -> Result<Run> {
    Ok(serde_json::from_slice(
        &fs::read(run_path().join("run.json"))
            .map_err(|_| "No saved AWS run. Use infra up first.")?,
    )?)
}
fn synth(scene: &str, name: &str, out: &Path) -> Result<()> {
    Book::load()?.get(scene)?;
    fs::create_dir_all(out)?;
    checked(
        Command::new("node")
            .arg("infra/app.cjs")
            .env("PIEPASS_SCENE", scene)
            .env("PIEPASS_RUN", name)
            .env("PIEPASS_OUT", out),
    )
}
fn account(region: &str) -> Result<String> {
    let out = Command::new("aws")
        .args([
            "sts",
            "get-caller-identity",
            "--region",
            region,
            "--query",
            "Account",
            "--output",
            "text",
        ])
        .env("AWS_PAGER", "")
        .output()?;
    if !out.status.success() {
        return Err("AWS identity lookup failed. Check sandbox credentials and region.".into());
    }
    let id = String::from_utf8(out.stdout)?.trim().to_owned();
    if id.len() != 12 || !id.bytes().all(|n| n.is_ascii_digit()) {
        return Err("Unexpected AWS account response.".into());
    }
    Ok(id)
}
impl Run {
    fn verify(&self) -> Result<()> {
        if self.account != account(&self.region)? {
            return Err("AWS account differs from this run.".into());
        }
        Ok(())
    }
    fn call(&self, action: &str, args: &[&str]) -> Result<()> {
        checked(
            Command::new("bash")
                .arg("scripts/aws-lab")
                .arg(action)
                .args(args)
                .env("FAIR", &self.fair)
                .env("FAIR_EXPIRES_AT", &self.expires_at)
                .env("AWS_REGION", &self.region)
                .env("AWS_DEFAULT_REGION", &self.region)
                .env("VISITOR_CIDR", &self.cidr)
                .env("AWS_PAGER", ""),
        )
    }
    fn endpoint(&self) -> Result<Endpoint> {
        let host = pki::saved(&run_path().join("host"))?
            .ok_or("Run infra up to finish base provisioning.")?;
        Ok(Endpoint {
            host,
            kitchen: 443,
            hatch: Some(8443),
            local: false,
        })
    }
}
fn start(region: String, cidr: String) -> Result<()> {
    if Path::new(".lab/aws-story").exists() {
        return Err("Recover the saved two-door story run before starting a new AWS fair.".into());
    }
    if !cidr
        .strip_suffix("/32")
        .is_some_and(|s| s.parse::<Ipv4Addr>().is_ok())
    {
        return Err("Use a single IPv4 address with /32.".into());
    }
    let state = run_path();
    fs::create_dir_all(state)?;
    if state.join("closing").exists() {
        return Err(
            "Finish teardown. Move the closed run directory aside before starting a new fair."
                .into(),
        );
    }
    let run = if state.join("run.json").exists() {
        let saved = config()?;
        if saved.region != region || saved.cidr != cidr {
            return Err("Run region or source address differs from the saved fair.".into());
        }
        saved.verify()?;
        saved
    } else {
        let id = account(&region)?;
        let token = Command::new("openssl")
            .args(["rand", "-hex", "5"])
            .output()?;
        if !token.status.success() {
            return Err("Unable to generate a fair name.".into());
        }
        let expires = Command::new("python3")
            .args(["-c", "from datetime import datetime, timedelta, timezone; print((datetime.now(timezone.utc)+timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%SZ'))"])
            .output()?;
        if !expires.status.success() {
            return Err("Unable to record the fair deadline.".into());
        }
        let run = Run {
            fair: format!("pie-{}", String::from_utf8(token.stdout)?.trim()),
            region,
            account: id,
            cidr,
            expires_at: String::from_utf8(expires.stdout)?.trim().to_owned(),
        };
        pki::save(&state.join("run.json"), &serde_json::to_string(&run)?)?;
        println!("AWS fair {} expires at {}", run.fair, run.expires_at);
        run
    };
    pki::ensure(state)?;
    synth("opening", &run.fair, &state.join("assembly"))?;
    run.call("up", &[])
}
pub fn manage(command: Infra) -> Result<()> {
    match command {
        Infra::Synth { scene } => {
            synth(&scene, "pie-preview", &Path::new(".lab/synth").join(&scene))
        }
        Infra::SynthStory { scene } => checked(
            Command::new("node")
                .arg("infra/story.cjs")
                .arg(&scene)
                .env("PIEPASS_RUN", "pie-preview")
                .env_remove("PIEPASS_OUT"),
        ),
        Infra::Up {
            region,
            visitor_cidr,
        } => start(region, visitor_cidr),
        Infra::Down => {
            let run = config()?;
            run.verify()?;
            pki::save(&run_path().join("closing"), "true")?;
            run.call("down", &[])
        }
    }
}
pub fn knock(actor: Actor, door: Door) -> Result<Verdict> {
    let state = run_path();
    if state.join("closing").exists() {
        return Err("This fair is closing.".into());
    }
    pki::validate(state)?;
    actors::knock(state, &config()?.endpoint()?, actor, door)
}
fn logged_probes(run: &Run, scene: &str) -> Result<()> {
    checked(
        Command::new("python3")
            .args(["scripts/live-probes", scene])
            .env("AWS_REGION", &run.region),
    )
}

pub fn scene(book: &Book, scene: &Scene, access_logs: bool) -> Result<()> {
    let state = run_path();
    if state.join("closing").exists() {
        return Err("This fair is closing.".into());
    }
    let run = config()?;
    run.verify()?;
    pki::validate(state)?;
    let endpoint = run.endpoint()?;
    let complete = pki::saved(&state.join("complete"))?;
    let pending = pki::saved(&state.join("pending"))?;
    if let Some(name) = &pending
        && name != &scene.id
    {
        return Err(format!("Resume pending scene {name} first.").into());
    }
    if complete.as_deref() != Some(&scene.id) {
        let next = match complete {
            Some(name) => {
                book.0
                    .iter()
                    .position(|s| s.id == name)
                    .ok_or("Unknown saved scene")?
                    + 1
            }
            None => 0,
        };
        if book.0.get(next).is_none_or(|s| s.id != scene.id) {
            return Err("Live scenes advance in story order. Replay the current scene or run its successor.".into());
        }
        scene.introduce(state)?;
        if scene.id == "recall" && pending.is_none() {
            if access_logs {
                logged_probes(&run, "before-recall")?;
            } else {
                scenes::baseline(state, &endpoint)?;
            }
        }
        pki::save(&state.join("pending"), &scene.id)?;
        synth(&scene.id, &run.fair, &state.join("assembly"))?;
        if scene.id == "recall" && !state.join("pki/bakery.crl.pem").exists() {
            pki::operate(state, "revoke")?;
        }
        run.call("apply", &[&scene.id])?;
    } else {
        scene.introduce(state)?;
    }
    if access_logs {
        logged_probes(&run, &scene.id)?;
    } else {
        scene.check(state, &endpoint)?;
    }
    pki::save(&state.join("complete"), &scene.id)?;
    if state.join("pending").exists() {
        fs::remove_file(state.join("pending"))?;
    }
    Ok(())
}
