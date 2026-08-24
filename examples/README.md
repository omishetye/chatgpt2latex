# Examples

Convert a public ChatGPT share link:

```powershell
chatgpt2latex "https://chatgpt.com/share/YOUR-SHARE-ID" -o ".\example-output"
```

The generated bundle contains:

```text
example-output/
├── conversation.tex
├── source.json
└── archive/
```

The repository intentionally does not include a copied third-party conversation as a fixture. Unit tests use synthetic conversation objects instead.
