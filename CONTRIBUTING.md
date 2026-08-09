# Contributing

1. Read [INTENTION.md](INTENTION.md) and [SPEC.md](SPEC.md).
2. Keep the validator **stdlib-only**.
3. Add a measured failure before new gates.
4. Run:

```bash
python3 -m opff.validate --selftest
python3 -m opff.validate --strict examples/minimal
```

5. Never commit real personal ledgers or secrets.
