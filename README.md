# Ansible Collection - adinda.harness

[![CI](https://github.com/asim10/adinda.harness/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/asim10/adinda.harness/actions/workflows/ci.yml)
[![codecov](https://codecov.io/gh/asim10/adinda.harness/graph/badge.svg?branch=main)](https://codecov.io/gh/asim10/adinda.harness)

Ansible modules for running and monitoring [Harness](https://www.harness.io/) pipelines through the Harness REST API.

## Contents

| Module | Purpose |
| --- | --- |
| `adinda.harness.pipeline_execute` | Start a pipeline execution, optionally with a branch and runtime inputs. |
| `adinda.harness.pipeline_execution_info` | Poll an execution until it reaches a terminal status. |

Full option and return documentation is available with `ansible-doc`:

```bash
ansible-doc adinda.harness.pipeline_execute
ansible-doc adinda.harness.pipeline_execution_info
```

## Requirements

- ansible-core 2.16 or newer
- Python 3 with PyYAML on the host that runs the modules (installed with ansible-core)
- A Harness API key (personal access token or service account token) that can execute and view the target pipeline

## Installation

Install from Galaxy:

```bash
ansible-galaxy collection install adinda.harness
```

Or build and install from a checkout:

```bash
ansible-galaxy collection build
ansible-galaxy collection install adinda-harness-*.tar.gz
```

Or list it in `requirements.yml`:

```yaml
collections:
  - name: adinda.harness
```

Packages must be installed from your approved internal package index.

## Usage

Store the API key in Ansible Vault or your secret manager. Never commit it. The `apikey` option is marked `no_log`.

### Start a pipeline and wait for it

```yaml
- name: Run Harness pipeline
  hosts: localhost
  gather_facts: false
  vars:
    harness_common: &harness_common
      apikey: "{{ harness_api_key }}"
      account_identifier: "AbCdEf123456"
      org_identifier: "default"
      project_identifier: "my_project"
  tasks:
    - name: Start the pipeline
      adinda.harness.pipeline_execute:
        <<: *harness_common
        pipeline_identifier: "deploy_app"
      register: run

    - name: Wait for the pipeline to finish
      adinda.harness.pipeline_execution_info:
        <<: *harness_common
        execution_id: "{{ run.execution_id }}"
        timeout: 1800
        interval: 15
      register: result

    - name: Show result
      ansible.builtin.debug:
        msg: "{{ result.status }} after {{ result.elapsed }}s"
```

### Pass runtime inputs

Inline, as a dictionary serialized to YAML:

```yaml
- adinda.harness.pipeline_execute:
    <<: *harness_common
    pipeline_identifier: "deploy_app"
    branch: "main"
    inputs:
      pipeline:
        identifier: deploy_app
        variables:
          - name: environment
            type: String
            value: staging
```

From a `.yaml` or `.yml` file on the target host. The file is validated and sent unchanged:

```yaml
- adinda.harness.pipeline_execute:
    <<: *harness_common
    pipeline_identifier: "deploy_app"
    inputs_file: /opt/harness/inputs/deploy_app.yml
```

`inputs` and `inputs_file` are mutually exclusive. The request body is sent as `application/yaml`.

## Module reference

### pipeline_execute

| Option | Required | Default | Description |
| --- | --- | --- | --- |
| `apikey` | yes | | Harness API key, sent in the `x-api-key` header. |
| `account_identifier` | yes | | Harness account identifier. |
| `org_identifier` | yes | | Organization identifier. |
| `project_identifier` | yes | | Project identifier. |
| `pipeline_identifier` | yes | | Pipeline to execute. |
| `branch` | no | | Git branch, for remote (Git Experience) pipelines. |
| `inputs` | no | | Runtime inputs as a dictionary. |
| `inputs_file` | no | | Path to a YAML file with runtime inputs. |
| `base_url` | no | `https://app.harness.io/gateway` | Harness API gateway URL. |

Returns `execution_id` (the plan execution UUID) and `response` (the parsed API response).

Check mode is supported and does not start an execution. Every real run reports `changed`.

### pipeline_execution_info

| Option | Required | Default | Description |
| --- | --- | --- | --- |
| `apikey` | yes | | Harness API key. |
| `account_identifier` | yes | | Harness account identifier. |
| `org_identifier` | yes | | Organization identifier. |
| `project_identifier` | yes | | Project identifier. |
| `execution_id` | yes | | Execution ID returned by `pipeline_execute`. |
| `wait` | no | `true` | Wait for a terminal status. `false` returns the current status once. |
| `timeout` | no | `3600` | Maximum seconds to wait. |
| `interval` | no | `10` | Seconds between polls. |
| `max_errors` | no | `3` | Consecutive failed API calls tolerated before failing. |
| `fail_on_status` | no | `true` | Fail when the execution ends in a status other than `Success` or `IgnoreFailed`. |
| `base_url` | no | `https://app.harness.io/gateway` | Harness API gateway URL. |

Returns `execution_id`, `status`, `finished`, `elapsed`, `polls` and `response` (the execution summary).

Terminal statuses: `Success`, `IgnoreFailed`, `Failed`, `Aborted`, `Expired`, `Errored`, `ApprovalRejected`, `FreezeFailed`, `AbortedByFreeze`. Matching is case-insensitive.

The module is read-only, never reports `changed`, and runs normally in check mode.

## Development

Layout:

```
plugins/modules/                 Modules
tests/unit/                      Unit tests (pytest, mocked API)
tests/integration/targets/       Integration tests (real Harness sandbox)
tests/utils/codecov.sh           Coverage report generation and upload
.github/workflows/ci.yml         CI pipeline
```

`ansible-test` requires the collection to live under `ansible_collections/adinda/harness`:

```bash
mkdir -p ~/work/ansible_collections/adinda
git clone <repository-url> ~/work/ansible_collections/adinda/harness
cd ~/work/ansible_collections/adinda/harness
```

### Unit tests

```bash
pip install -r tests/unit/requirements.txt
python -m pytest tests/unit -v
# or through ansible-test
ansible-test units --venv --python 3.12 --requirements
```

### Sanity tests

```bash
ansible-test sanity --venv --python 3.12 --requirements
```

### Integration tests

The integration target calls the real Harness API and creates executions. Use a harmless sandbox pipeline (for example a single shell step). The target skips itself when the variables below are not set.

```bash
export HARNESS_API_KEY=...
export HARNESS_ACCOUNT=...
export HARNESS_ORG=...
export HARNESS_PROJECT=...
export HARNESS_PIPELINE=...
ansible-test integration pipeline_execute --venv --python 3.12 --requirements --allow-unsupported
```

### Continuous integration

`.github/workflows/ci.yml` runs on GitHub Actions:

- Sanity and unit tests on ansible-core 2.16, 2.17, 2.18 and the latest pre-release (non-blocking).
- Integration tests on pushes to `main` and manual runs only, never on pull requests, in the protected `harness-sandbox` environment.
- Coverage upload to Codecov from the unit and integration jobs.

Required repository secrets:

| Secret | Used for |
| --- | --- |
| `PIP_INDEX_URL` | Approved internal package index used for all pip installs |
| `HARNESS_API_KEY`, `HARNESS_ACCOUNT`, `HARNESS_ORG`, `HARNESS_PROJECT`, `HARNESS_PIPELINE` | Integration tests |
| `CODECOV_TOKEN` | Coverage upload (optional; upload is skipped when unset) |

## License

GNU General Public License v3.0 or later. See [COPYING](https://www.gnu.org/licenses/gpl-3.0.txt).
