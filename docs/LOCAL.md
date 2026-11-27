# Proof of Crust on loopback

Run the illustrated story in a terminal. Two Rust listeners on your own machine stand in for the shop counter and the kitchen. Each knock opens a fresh TLS 1.3 connection. OpenSSL verifies the door’s name, presents the caller’s certificate and proves possession of its private key. All of this runs without an AWS account or a DNS change.

## Set the table

From the checkout root, use Rust 1.89 or newer, Bash, Python 3 and OpenSSL 3. Run the blocks in the same shell.

```bash
cargo build --locked
piepass() { ./target/debug/piepass "$@"; }
pki=.lab/story/pki
```

For the whole show in one sitting, run `piepass story`. To stop between scenes, follow the commands below. Each scene loads its own door policy and reuses the same badges. The first scene you run creates the keys and certificates in `.lab/story/pki`.

The badges expire after seven days. To start again with newly issued badges, move `.lab/story` to a private backup outside the checkout and run `piepass story`. To inspect a badge from this run, use OpenSSL with the `$pki` path above. The separate kitchen-and-hatch lab reads its own fixtures when you run `piepass badge`.

## Opening bell

Ribbon collects wrapping string at the shop counter. Pip, the lead baker, checks the pies in the kitchen. Both doors accept badges from Proof of Crust and its sister orchard.

```bash
piepass story opening
openssl crl2pkcs7 -nocrl -certfile "$pki/shared.pem" | openssl pkcs7 -print_certs -noout
```

Look for two HTTP 200 receipts, one for the pies and one for a spool of red string. The PEM bundle names both badge issuers. The client uses a separate CA file, `proof-of-crust/doors/ca.pem` under the PKI directory, to authenticate each door.

## Ribbon takes the wrong door

```bash
piepass story wrong-door
```

Ribbon asks for `GET /string` twice with the same bow badge. The kitchen answers `HTTP/1.0 404 Not Found` and `No string in the kitchen.` That reply came from inside the kitchen. Next door the counter answers `HTTP/1.0 200 OK` and hands her the string.

## Bakers and apple deliveries only

```bash
piepass story job-check
```

The kitchen now checks the URI SAN in each badge. Pip and Fern, the apprentice, have separate certificates with names beginning `spiffe://bakery/oven/`. Each gets a kitchen receipt. Ribbon’s URI is `spiffe://bakery/gifts`. The kitchen refuses her during TLS with `SSL alert number 49` and no HTTP response. The shop counter still gives her string.

## Make way for the apples

```bash
piepass story delivery
openssl x509 -in "$pki/cart.pem" -noout -nameopt RFC2253 -subject -issuer -serial -ext subjectAltName
```

The hare brings the apples through the kitchen door. Its second admission rule accepts the exact URI `spiffe://orchard/fair/apple-cart`. A freshly issued cart certificate shows `subject=CN=apple-cart`, the Fair orchard CA as issuer, and that exact URI. The admitted cart gets a kitchen receipt.

## Revoke the brass apple

Pip loses her badge at the market. The Pie Pincher picks it up and decides the kitchen can wait until morning. Pip reports the loss that evening.

```bash
piepass story recall
openssl crl -in "$pki/bakery.crl.pem" -noout -verify -CAfile "$pki/bakery/ca.pem"
openssl crl -in "$pki/bakery.crl.pem" -noout -text
openssl x509 -in "$pki/bakery/ca.pem" -noout -ext subjectKeyIdentifier
```

The bakery signs a certificate revocation list (CRL) containing Pip’s serial, `1000`, with reason `Key Compromise`. On a fresh rehearsal, the CRL’s Authority Key Identifier matches the Subject Key Identifier printed for the bakery CA. Both doors check that list. Look for two different arrivals at the kitchen:

- **The crow stays outside.** He presents Pip’s `apple.pem` and uses her private key. The kitchen ends TLS with `SSL alert number 44`. There is no HTTP response.
- **Fern goes to work.** She presents her own `spruce.pem` on a new connection. The kitchen returns `HTTP/1.0 200 OK` and its pie receipt.

The scene also checks the counter’s refusal of the crow, Ribbon’s counter receipt and the hare’s kitchen receipt. The hare’s serial is also `1000`, but the orchard issued it. A failed Fern probe makes the kitchen result inconclusive.

## At the feast

Fern carries the pies out of the kitchen. At the village hall, she serves the crow a slice.

## The cookie courier

```bash
piepass story turtle
```

The cookie courier asks the shop counter for string. His certificate verifies under the Cookie Factory CA. The counter trusts the other two issuers and returns `SSL alert number 48`. Ribbon makes the same request with her bakery badge and gets the spool.

The alert numbers above come from the local Rust listeners. The illustrated walkthrough shows the AWS run, where the client can receive an empty response on rejection. The matching NLB access record gives the listener’s verification result.
