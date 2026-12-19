---
id: B01-discount-ignored
kind: bugfix
size: small
setup: patch
hidden_tests: [Shop.Api.UnitTests/UseCases/PlaceOrder/PlaceOrderHandlerTests.cs]
hidden_tests_sha: [8d1f0c4be2a9375e61f0d9c2b4a7e3f51c6d8a90]
---
Bug: discount codes are accepted at checkout but customers are charged the full price. The code shows as applied, but the order total doesn't change.
