mod actors;
mod infra;
mod pki;
mod scenes;
mod story_door;

use clap::{Parser, Subcommand};
use std::{error::Error, fs, path::Path, process::Command};

type Result<T> = std::result::Result<T, Box<dyn Error>>;
fn checked(cmd: &mut Command) -> Result<()> {
    let status = cmd.status()?;
    if !status.success() {
        return Err(format!(
            "{} exited with {status}",
            cmd.get_program().to_string_lossy()
        )
        .into());
    }
    Ok(())
}

#[derive(Parser)]
#[command(
    name = "piepass",
    version,
    about = "Proof of Crust winter fair mTLS lab (run from checkout root)"
)]
struct Cli {
    #[command(subcommand)]
    command: Action,
}
#[derive(Subcommand)]
enum Action {
    #[command(hide = true)]
    StoryDoor { scene: String },
    /// Issue the local demo certificates.
    Pki {
        #[command(subcommand)]
        command: Pki,
    },
    /// Read the subject, issuer, serial, and SAN from a badge.
    Badge { actor: actors::Actor },
    /// Synthesize locally or explicitly manage a sandbox deployment.
    Infra {
        #[command(subcommand)]
        command: infra::Infra,
    },
    /// Play every scene with the same keys.
    Rehearse,
    /// Rehearse the two-door Proof of Crust story. Use "turtle" for the extra issuer-trust check.
    Story {
        #[arg(value_parser = ["opening", "wrong-door", "job-check", "delivery", "recall", "turtle"])]
        scene: Option<String>,
    },
    /// Run one scene locally, or advance the explicitly provisioned AWS fair.
    Scene {
        name: String,
        #[arg(long)]
        aws: bool,
        /// Correlate OpenSSL probes with enabled sandbox NLB TLS logs.
        #[arg(long, requires = "aws")]
        access_logs: bool,
    },
    /// Show and execute one raw OpenSSL probe against a local scene.
    Probe {
        scene: String,
        actor: actors::Actor,
        door: actors::Door,
    },
    /// Try one fresh connection under the last scene's policy.
    Knock {
        actor: actors::Actor,
        door: actors::Door,
        #[arg(long)]
        aws: bool,
    },
}
#[derive(Subcommand)]
enum Pki {
    Init,
}

fn run() -> Result<()> {
    let cli = Cli::parse();
    if !Path::new("lab/scenes.json").is_file() {
        return Err("Run piepass from the Proof of Crust checkout root.".into());
    }
    if let Action::StoryDoor { scene } = &cli.command {
        return story_door::serve(scene);
    }
    fs::create_dir_all(".lab")?;
    let lock = fs::OpenOptions::new()
        .create(true)
        .truncate(false)
        .write(true)
        .open(".lab/runner.lock")?;
    lock.try_lock()
        .map_err(|_| "Another piepass command is using this checkout.")?;
    let local = Path::new(".lab/local");
    let book = scenes::Book::load()?;
    match cli.command {
        Action::StoryDoor { .. } => unreachable!(),
        Action::Pki { .. } => pki::ensure(local),
        Action::Badge { actor } => {
            pki::ensure(local)?;
            pki::badge(local, actor)
        }
        Action::Probe { scene, actor, door } => {
            let scene = book.get(&scene)?;
            pki::ensure(local)?;
            if scene.revoked {
                pki::operate(local, "revoke")?;
            }
            let server = scenes::Local::start(local, scene)?;
            let port = server.endpoint.port(door)?;
            checked(
                Command::new("bash")
                    .arg("scripts/probe")
                    .arg(local.join("pki"))
                    .arg(format!("127.0.0.1:{port}"))
                    .arg(door.hostname())
                    .arg(actor.stem().unwrap_or("")),
            )
        }
        Action::Infra { command } => infra::manage(command),
        Action::Story { scene } => {
            let mut command = Command::new("python3");
            command.env("PIEPASS_BIN", std::env::current_exe()?);
            command.arg("scripts/shared-kitchen").args(scene);
            checked(&mut command)
        }
        Action::Rehearse => {
            pki::ensure(local)?;
            for scene in &book.0 {
                book.local(local, scene)?;
            }
            println!("All five scenes passed with the same badges.");
            Ok(())
        }
        Action::Scene {
            name,
            aws,
            access_logs,
        } => {
            let scene = book.get(&name)?;
            if aws {
                infra::scene(&book, scene, access_logs)
            } else {
                pki::ensure(local)?;
                book.local(local, scene)
            }
        }
        Action::Knock { actor, door, aws } => {
            let verdict = if aws {
                infra::knock(actor, door)?
            } else {
                pki::ensure(local)?;
                let name = pki::saved(&local.join("scene"))?.unwrap_or_else(|| "opening".into());
                let server = scenes::Local::start(local, book.get(name.trim())?)?;
                actors::knock(local, &server.endpoint, actor, door)?
            };
            if verdict.accepted() {
                Ok(())
            } else {
                Err("Door refused this knock.".into())
            }
        }
    }
}
fn main() -> std::process::ExitCode {
    match run() {
        Ok(()) => std::process::ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("piepass: {e}");
            std::process::ExitCode::FAILURE
        }
    }
}
