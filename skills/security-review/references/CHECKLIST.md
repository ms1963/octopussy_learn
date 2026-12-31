# Security checklist

## Input handling
- Shell commands built from input (`shell=True`, string concatenation)?
- SQL built with string formatting instead of parameters?
- `eval`, `exec`, `pickle.loads`, `yaml.load` without SafeLoader on untrusted data?
- File paths from input without normalising and checking the base folder?

## Secrets
- Keys, tokens or passwords in source, config, logs or error messages?
- Secrets passed to child processes or tools that do not need them?

## Authentication and authorization
- Endpoints without authentication? Default or fixed admin keys?
- Comparison of secrets with `==` instead of a constant-time function?

## Network
- Servers bound to 0.0.0.0 without need? Missing Origin checks on local HTTP servers?
- TLS verification disabled?

## Agents and tools
- Tool output from the web or files passed to the model without delimiting it as data?
- Dangerous tools callable without approval? Missing call budget or timeouts?
