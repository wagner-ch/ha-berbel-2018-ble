# Local development with Aider + Ollama

For the owner's Linux notebook: AMD Ryzen AI 9 HX 370, integrated Radeon 890M, 128 GB system RAM. Use the local model for focused code changes and tests, ChatGPT for protocol and architecture reviews when useful, and GitHub for version control. The local model does not consume your ChatGPT account's inference allowance. Nothing in this setup needs access to HAOS or the Bluetooth dongle.

## 1. Prepare the repository

Clone the existing GitHub project locally using your normal configured Git authentication. Do not provide access tokens to the model. In the example below, substitute your actual GitHub URL.

```bash
git clone git@github.com:wagner-ch/ha-berbel-2018-ble.git
cd ha-berbel-2018-ble
```

The repository already has the source and guidance. The package is `custom_components/berbel_2018_ble/` (HACS-compatible layout). Keep the original working source/tag locally; do not create or move release tags without approval. The following commands illustrate a new baseline only and are not needed for this existing repository:

```bash
git add custom_components/berbel_2018_ble tests README.md
git commit -m "Initial working Berbel 2018 BLE integration"
git tag v0.1.0
```

Review first: the delivered version contains the owner's default hood MAC. Keep this initial repository private if retaining that baseline; before making a repo public, redact personal data from **all history**, not just the current file, or start a clean public repository with a generic default. Do not publish decompiled Android source or raw private captures.

Copy the four documentation files into the repo root and commit them separately. GitHub project setup (main branch protection; pull request review required; no force pushes) is manual. Use your normal Git authentication to push the baseline and tag if not already done; follow the actual remote/default branch name.

Add or merge these entries into the repository's `.gitignore`:

```gitignore
__pycache__/
*.py[cod]
.venv/
.aider*
.env
*.log
```

If choosing to version an Aider config later, ignore its local history/cache specifically rather than all `.aider*`. Avoid putting secrets in prompts, commits or model settings.

## 2. Install Ollama

If installed, check `ollama --version` and move to step 3. Otherwise use the official Linux installation instructions: https://docs.ollama.com/linux. For example, download then inspect the install script before running it:

```bash
curl -fsSL https://ollama.com/install.sh -o /tmp/install-ollama.sh
less /tmp/install-ollama.sh
sh /tmp/install-ollama.sh
ollama --version
```

On a systemd installation, check the service with `systemctl status ollama`. If not installed as a service, run `ollama serve` in a dedicated terminal instead. Do not run both. Leave the local API listening on the default loopback address, not exposed to the LAN/Internet. Check:

```bash
curl -s http://127.0.0.1:11434/api/tags
```

Ollama's current Linux AMD support documentation lists the HX 370 in its supported Ryzen AI family with ROCm v7. Vulkan is another supported backend. This is not a guarantee of working GPU acceleration with your installed kernel, drivers and iGPU memory allocation; verify rather than assuming it. Don't replace working GPU drivers or modify BIOS for this project unless a specific blocker is diagnosed.

## 3. Download a coding model

Start with Qwen3-Coder 30B (Q4 quantized local Ollama tag approximately 19 GB). This is a practical starting candidate, not a claim that it is the best model available or that it will perform every task correctly.

```bash
ollama pull qwen3-coder:30b
ollama run qwen3-coder:30b
```

Try a small prompt, e.g. “Write a Python function that extracts bit 9 from a three-byte little-endian BLE packet and rejects inputs shorter than three bytes.” Use `/bye` to exit the interactive model. Check the loaded model while it is running:

```bash
ollama ps
```

Look at PROCESSOR (CPU/GPU split) and CONTEXT. Full GPU offload can be faster, but integrated GPU memory allocation and bandwidth matter; having 128 GB RAM does not mean 128 GB is automatically available as GPU memory. CPU or mixed execution is valid if it is fast enough.

If performance is poor, collect these outputs before changing drivers:

```bash
ollama ps
lspci -k | grep -A3 -Ei 'vga|display|3d controller'
ls -l /dev/kfd /dev/dri/render* 2>/dev/null
journalctl -u ollama -b -n 100 --no-pager
```

(The journal command applies if Ollama is running as a system service.) Check AMD device access and backend logs using the official GPU/troubleshooting docs. Do not run Ollama as root just to work around access errors. On a service installation, verify the service user has the applicable render/video device permissions.

### Context sizing

Aider normally adjusts the Ollama request context to fit input plus reply. Start small: only the relevant project files and the three short instruction/spec/roadmap files. An actual context window of roughly 16K–32K should be a reasonable first experiment for this small repository, not a hard requirement; watch `/tokens` and `ollama ps`. Use a bigger window when needed, but extra context consumes memory and can slow inference. Ollama's current docs recommend 64K+ for broad agentic coding workloads; a focused task in this small project can be tested at smaller settings and increased when needed. If driver memory permits, try 64K.

If context must be set explicitly, Aider's Ollama docs describe `.aider.model.settings.yml` with a `num_ctx` extra parameter. Use the exact provider/model name used by Aider:

```yaml
- name: ollama_chat/qwen3-coder:30b
  extra_params:
    num_ctx: 32768
```

Keep it local initially. Restart Aider, verify actual CONTEXT in Ollama, and raise the value if the request and a full reply will not fit. Do not force 256K merely because the model advertises it. If serving manually, the server's default can be set using `OLLAMA_CONTEXT_LENGTH=32768 ollama serve`; do not launch a second service. An Aider request's explicit context may override the server default.

## 4. Install Aider in isolation

You previously used a newer system Python on your notebook. Use an isolated Aider install with Python 3.12 instead of installing its dependencies into your Python 3.14 environment. On a Linux system with uv already installed:

```bash
uv tool install --python 3.12 --with pip aider-chat
aider --version
```

If uv is not installed, see the official Aider installation page for its installer, or install uv via your distro/package manager or https://docs.astral.sh/uv/getting-started/installation/. You may also use `pipx install --python python3.12 aider-chat` if you have Python 3.12 and pipx. Do not use sudo pip or mix Aider with HA's Python environment. For project tests, use Python 3.12+ independently (the initial tests need only the standard library).

Check relevant CLI options with `aider --help` if your version differs. Ollama provider syntax is `ollama_chat/<model>`.

## 5. Test the original project and create a feature branch

From the repository root with a clean working tree:

```bash
python3.12 -m unittest discover -s tests -v
git status --short
git switch main
git pull --ff-only
# Create a task branch for the next explicitly approved ROADMAP item.
```

The original archive has 15 passing fake-BLE/D-Bus tests. No actual Bluetooth is involved. If the baseline fails on your system, resolve it before asking the local model to change code.

## 6. Start the local coding agent

Run from the root of the feature branch. Explicitly load instruction files as **read-only**; do not rely on Aider discovering AGENTS.md automatically.

```bash
export OLLAMA_API_BASE=http://127.0.0.1:11434

aider \
  --model ollama_chat/qwen3-coder:30b \
  --weak-model ollama_chat/qwen3-coder:30b \
  --no-auto-commits --no-dirty-commits \
  --read AGENTS.md \
  --read PROTOCOL.md \
  --read ROADMAP.md
```

Both main and weak models are explicitly local. Avoid cloud tags and cloud model fallbacks. If you have global Aider configuration for other providers, check `/settings` after launch to make sure model selections are local. Disable any optional analytics if desired through Aider's configuration/interactive choice. No API key is required for the default local Ollama endpoint.

For a new task, use the current authorized task in ROADMAP.md. The fan prompt is historical. It requires a plan before edits. In Aider, you can optionally use `/ask` to discuss the plan without modifying files; then use `/code` to switch to coding.

To give the model focused file context when implementing, use:

```text
/add custom_components/berbel_2018_ble/const.py custom_components/berbel_2018_ble/connection.py custom_components/berbel_2018_ble/__init__.py tests/test_berbel.py
/read custom_components/berbel_2018_ble/protocol.py custom_components/berbel_2018_ble/light.py
```

Approve adding new fan/test files when needed. If it needs to change a read-only file for a specific reason, explicitly approve that file. Keep gatt.py and unrelated code read-only unless genuinely needed. Do not indiscriminately add the whole history, captures, or HA installation.

## 7. Review each task before committing

After Aider produces the implementation, exit or use its `/diff` to inspect. Run independently:

```bash
git status --short
git diff --stat
git diff
git diff --check
python3.12 -m unittest discover -s tests -v
python3.12 -m compileall -q custom_components/berbel_2018_ble scripts
```

Untracked new files do not appear in plain git diff; inspect them too before staging. Confirm the agent has not removed GATT registration, sent a startup command, added fallback guesses, modified unrelated protocols or weakened tests. Have ChatGPT review the diff if it is large, unclear, or changes the shared connection. If needed, send a small redacted diff or the relevant tests and protocol excerpt; no need to re-upload the entire conversation.

Once you approve the code, stage reviewed files, commit and push the feature branch through Git (historical fan task example; use the actual approved branch for future tasks):

```bash
git add custom_components/berbel_2018_ble tests README.md
git diff --cached --check
git diff --cached
git commit -m "Add provisional notification-confirmed fan control"
git push -u origin release/0.2.0  # only after owner authorizes
```

Open a **draft pull request**, carry out the B02-B hardware acceptance on HAOS, record results, fix issues in the same branch, and only merge after approval. Keep the known-good ZIP/integration folder for rollback; remove the experimental branch version and restore baseline if initialization fails. Do not let the coding agent operate your live HA instance.

## Evaluation: is local development working well?

Evaluate the first feature by: correct diff, no regressions, complete evidence-based tests, time to usable patch, inference speed and amount of human correction. If the local model repeatedly produces malformed search/replace blocks, try `--edit-format whole` on a very small file set, or break the work into still smaller subtasks. If it misunderstands async lifecycle/confirmation, use ChatGPT to review the particular issue rather than changing the working handshake randomly. Reuse this workflow one task at a time; don't assume a larger model will automatically fix missing protocol evidence.

## Official references

- Ollama Linux: https://docs.ollama.com/linux
- Ollama AMD/GPU support: https://docs.ollama.com/gpu
- Ollama troubleshooting: https://docs.ollama.com/troubleshooting
- Ollama context sizing: https://docs.ollama.com/context-length
- Qwen3-Coder 30B model: https://ollama.com/library/qwen3-coder:30b
- Aider installation: https://aider.chat/docs/install.html
- Aider + Ollama (context settings, provider): https://aider.chat/docs/llms/ollama.html
- Aider read-only conventions: https://aider.chat/docs/usage/conventions.html
- Aider options: https://aider.chat/docs/config/options.html
- Aider in-chat commands: https://aider.chat/docs/usage/commands.html
- HA Bluetooth developer reference: https://contributors.home-assistant.io/core/integrations/bluetooth/
