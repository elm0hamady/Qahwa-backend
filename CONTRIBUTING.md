# Contributing

Set up the development environment using the [README](README.md). Use a disposable database for tests and test accounts for email verification.

For changes to models, include the corresponding Django migrations. For changes to API requests or responses, update the serializers or OpenAPI annotations and verify the generated schema.

Run the checks in the README before opening a pull request. Describe the behavior affected and the checks you ran. Keep changes focused and exclude local settings, credentials, and test data.
