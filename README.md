# Proof of Crust

At six on the morning of the winter feast, a crow presented a badge at the kitchen door. Neither of the bakers has feathers.

An illustrated walkthrough of **mutual TLS on AWS Network Load Balancers**. Follow a mouse, a gift wrapper and an apple cart through two bakery doors. At each door, you can see the certificate the caller offers, what the client receives, and what the load balancer records.

[**Play the walkthrough →**](https://raycoll.github.io/proof-of-crust/)

<a href="https://raycoll.github.io/proof-of-crust/"><img src="art/village-matinee-shop.jpg" width="620" alt="Play Proof of Crust. At the left window a squirrel wraps parcels. At the right, six pies cool behind glass."></a>

Use **←** and **→** to turn the pages. The terminal scenes pair AWS CLI and OpenSSL commands with output from the AWS run. Choose **Static version** to read at your own pace or **Access log →** to see the NLB record for that connection. Watching requires only a browser.

## Two doors, one trust store

Proof of Crust and its sister orchard each issue badges. The shop counter and kitchen initially trust both issuers. Ribbon needs string to wrap parcels. When she takes her badge to the kitchen by mistake, the kitchen answers `GET /string` with `404 Not Found`. Only the kitchen server could have sent that reply. Ribbon got inside.

```mermaid
flowchart LR
    Bakery["Proof of Crust CA"] --> Store["Shared client trust store"]
    Orchard["Fair orchard CA"] --> Store
    Store --> Counter["shopcounter.bakery · NLB TLS listener"]
    Store --> Kitchen["kitchen.bakery · NLB TLS listener"]
    Counter --> String["Wrapping counter · GET /string"]
    Kitchen --> Pies["Kitchen · GET /pies"]
```

Pick a scene to inspect the evidence.

| Scene | What to look for |
| --- | --- |
| [Ribbon takes the wrong door](https://raycoll.github.io/proof-of-crust/#wrong-receipt) | A backend HTTP response shows how far a trusted badge got. |
| [The kitchen changes its rules](https://raycoll.github.io/proof-of-crust/#kitchen-filter) | A URI SAN prefix admits the bakers. An exact URI admits the orchard cart. Try Ribbon’s same badge again and compare the kitchen with the counter. |
| [Pip loses her badge](https://raycoll.github.io/proof-of-crust/#report) | The bakery revokes Pip’s certificate. The crow tries Pip’s credential. Fern then opens the same door with her own. |

## Run it locally

The Rust CLI, `piepass`, puts both doors on loopback. It issues real certificates and uses OpenSSL for the connections. You can run the whole story without an AWS account. From the repository root, use Rust 1.89+, Bash, OpenSSL 3+, and Python 3 with TLS 1.3 support.

```bash
cargo build --locked
./target/debug/piepass story
```

Replay Ribbon’s visit before and after the kitchen changes its rule.

```bash
./target/debug/piepass story wrong-door
./target/debug/piepass story job-check
```

The first run creates badges under `.lab/story/pki`. The local guide shows how to inspect them, repeat each scene, and verify the signed revocation list. [Local terminal walkthrough](docs/LOCAL.md)

## Inspect the AWS setup

With Node.js 22+ and npm installed, synthesize the two-door configuration and read the kitchen listener’s identity filters.

```bash
npm ci
./target/debug/piepass infra synth-story job-check
cat .lab/synth/story/job-check/Kitchen.listener.json
```

Synthesis runs locally. The AWS guide covers provisioning, probes, log collection and teardown. [AWS lab guide](docs/WALKTHROUGH.md) · [Tests](docs/TESTING.md) · [Design decisions](docs/DECISIONS.md) · [The artwork](docs/ART.md)

<details>
<summary>Earlier editions</summary>

For a hands-on exercise in exact subject-CN matching and separate trust stores, run `./target/debug/piepass rehearse`. This lab pairs the kitchen with an orchard delivery hatch. Its `badge`, `probe` and `knock` commands use a separate set of credentials in `.lab/local/pki`. [Five-scene lab](docs/WALKTHROUGH.md#the-five-scene-lab) · [Scene cards (PDF)](art/winter-fair.pdf)

The short film and picture book follow an earlier local rehearsal in which a magpie gets into the kitchen once with the stolen badge. Both predate the AWS recording in the walkthrough. [The lost badge (short film)](art/the-lost-badge.mp4) · [Picture book (PDF)](art/the-lost-badge.pdf)

</details>
