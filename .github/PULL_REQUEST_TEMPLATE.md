# Pull Request Template — PhantomNet

## Summary
Explain what this PR changes and why.

## Related Issues
Closes #<issue-number>

## Change Type
- [ ] Bug fix
- [ ] Feature
- [ ] Security / governance improvement
- [ ] Documentation
- [ ] Deployment / install scripts

## Verification
Commands executed and exact results:

```text
<paste test/lint/build command outputs here>
```

## Security Invariants Checklist (Required — see CONTRIBUTING.md)
- [ ] No code path bypasses human approval gates for `block`, `isolate`, or `terminate` actions.
- [ ] No adapter failure is silently converted into a containment success.
- [ ] No hardcoded or logged secrets (`.env`, API keys, tokens, HMAC keys).
- [ ] Response-governance / audit changes include automated tests in this PR.
- [ ] `CHANGELOG.md` updated under `[Unreleased]` for user-visible changes.
- [ ] `python3 scripts/check_security_invariants.py` passes.
