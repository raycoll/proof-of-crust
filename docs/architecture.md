# Two doors, one trust store

The wrapping counter and the kitchen each have an AWS Network Load Balancer. Each TLS listener checks the caller’s certificate against the same trust store, then forwards admitted connections to its own backend.

```mermaid
flowchart LR
    Bakery["Proof of Crust CA"] --> Store["Shared client trust store"]
    Orchard["Fair orchard CA"] --> Store
    Store --> Counter["shopcounter.bakery · NLB TLS listener"]
    Store --> Kitchen["kitchen.bakery · NLB TLS listener"]
    Counter --> String["Wrapping counter · GET /string"]
    Kitchen --> Pies["Kitchen · GET /pies"]
```

When the kitchen tightens its rules, its listener also checks the URI in the client certificate. The counter continues accepting valid client certificates from either issuer.
