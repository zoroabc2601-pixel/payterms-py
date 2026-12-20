# Changelog

All notable changes to this project are documented here. The format
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and
this project adheres to [Semantic Versioning](https://semver.org/).
A changed due date for an existing conformance vector is a major
bump with a migration note.

## [Unreleased]

### Added

- Initial Python implementation of payterms: parser for Net/EOM/
  MFI/prox/business-day/discount/immediate term shapes, due-date
  engine with TARGET2/UK/US calendars (2024–2028) and
  following/preceding/modified-following rolls, exact integer
  discount math, explanation traces, structured errors, and a
  `payterms` CLI.
- Shared 126-case conformance-vector suite with the TypeScript
  implementation; both must produce identical results.
