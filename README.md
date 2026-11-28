# Proof of Crust

a very whimsical and festive (metaphorical) walkthrough of mTLS on AWS Network Load Balancers (NLBs).

[**Play the walkthrough →**](https://raycoll.github.io/proof-of-crust/)

<a href="https://raycoll.github.io/proof-of-crust/"><img src="art/village-matinee-shop.jpg" width="620" alt="Play Proof of Crust. At the left window a squirrel wraps parcels. At the right, six pies cool behind glass."></a>

Use **←** and **→** to navigate.

## metaphors

- **doors:** The shop counter and the kitchen each have a TLS listener on an NLB. With mutual TLS (mTLS), the caller verifies the door’s certificate and the door verifies the caller’s client certificate.
- **badges and seals:** A badge is a client certificate. Its seal shows which certificate authority signed it. Both doors trust the bakery and its sister orchard. Presenting a badge also requires proof that the caller holds its matching private key.
- **kitchen notice:** “Bakers” and “Orchard apple cart” are the jobs allowed through the kitchen door. The NLB listener checks the URI in the certificate’s subject alternative name against certificate filter rules.
- **revocation ledger:** When Pip’s badge goes missing, the bakery adds its serial number to a signed certificate revocation list. doors enforce the list.
- **receipts:** A receipt is an HTTP response from the service behind a door. Only possible if access through the door was allowed.

### wrong door

Ribbon needs string to wrap parcels. When she takes her badge to the kitchen by mistake, the kitchen answers `GET /string` with `404 Not Found`. Her badge worked, showing an access control problem, solved by further certificate filtering capability on NLB.

[Architecture diagram of the two doors and their shared trust store](docs/architecture.md)

## Local Runs

```bash
cargo build --locked
./target/debug/piepass story
```

Example: Replay Ribbon’s visit before and after the kitchen changes its rule.

```bash
./target/debug/piepass story wrong-door
./target/debug/piepass story job-check
```

The first run creates badges under `.lab/story/pki`. The local guide shows how to inspect them, repeat each scene, and verify the signed revocation list. [Local terminal walkthrough](docs/LOCAL.md)

guides cover provisioning, probes, log collection and teardown. [AWS lab guide](docs/WALKTHROUGH.md) · [Tests](docs/TESTING.md) · [Design decisions](docs/DECISIONS.md) · [The artwork](docs/ART.md)
