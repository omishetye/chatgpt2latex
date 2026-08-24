# Security policy

`chatgpt2latex` processes untrusted public conversation content and emits TeX. The project therefore treats TeX generation as a security boundary.

## Supported version

Security fixes are applied to the latest release line.

## Reporting a vulnerability

Please use GitHub's private vulnerability reporting feature if it is enabled for the repository. If it is not enabled, open a minimal issue that does not include exploit details and ask the maintainer for a private reporting channel.

## Security model

The renderer must not turn arbitrary chat content into unrestricted executable TeX. In particular, file-reading, file-writing, shell-escape, macro-definition, package-loading, and other stateful primitives are not accepted from chat content.

The archive layer intentionally preserves the original source separately from the reader-facing TeX. A rejected math span should become a readable literal fallback, not executable TeX.
