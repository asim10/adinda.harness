#!/usr/bin/python
# -*- coding: utf-8 -*-

# (c) 2022 Thales Group. All rights reserved.
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r'''
---
module: pipeline_execute
short_description: Execute a Harness pipeline
description:
  - Triggers an execution of a Harness pipeline through the Harness REST API.
  - Optionally passes runtime inputs and a Git branch for remote pipelines.
author:
  - Asim Dinda (@asim10)
version_added: "1.0.0"
requirements:
  - PyYAML
  - A Harness API key with permission to execute the pipeline.
options:
  apikey:
    description:
      - Harness API key (personal access token or service account token).
      - Sent in the C(x-api-key) header.
    type: str
    required: true
  account_identifier:
    description: Harness account identifier.
    type: str
    required: true
  org_identifier:
    description: Harness organization identifier.
    type: str
    required: true
  project_identifier:
    description: Harness project identifier.
    type: str
    required: true
  pipeline_identifier:
    description: Identifier of the pipeline to execute.
    type: str
    required: true
  branch:
    description: Git branch of the pipeline. Only applies to remote (Git Experience) pipelines.
    type: str
    required: false
  inputs:
    description:
      - Runtime inputs passed to the pipeline, serialized to YAML in the request body.
      - Mutually exclusive with I(inputs_file).
    type: dict
    required: false
  inputs_file:
    description:
      - Path to a YAML file (C(.yaml) or C(.yml)) on the target host containing the runtime inputs.
      - The file is validated and sent as the request body.
      - Mutually exclusive with I(inputs).
    type: path
    required: false
  base_url:
    description: Base URL of the Harness API gateway.
    type: str
    required: false
    default: https://app.harness.io/gateway
notes:
  - Check mode is supported; no execution is triggered and C(changed) is V(false).
  - Every successful run reports C(changed=true) because a new execution is created.
'''

EXAMPLES = r'''
- name: Execute a pipeline
  adinda.harness.pipeline_execute:
    apikey: "{{ harness_api_key }}"
    account_identifier: "AbCdEf123456"
    org_identifier: "default"
    project_identifier: "my_project"
    pipeline_identifier: "deploy_app"
  register: result

- name: Execute a remote pipeline on a branch with runtime inputs
  adinda.harness.pipeline_execute:
    apikey: "{{ harness_api_key }}"
    account_identifier: "AbCdEf123456"
    org_identifier: "default"
    project_identifier: "my_project"
    pipeline_identifier: "deploy_app"
    branch: "main"
    inputs:
      pipeline:
        variables:
          - name: environment
            type: String
            value: staging
  register: result

- name: Execute a pipeline with runtime inputs from a YAML file
  adinda.harness.pipeline_execute:
    apikey: "{{ harness_api_key }}"
    account_identifier: "AbCdEf123456"
    org_identifier: "default"
    project_identifier: "my_project"
    pipeline_identifier: "deploy_app"
    inputs_file: /opt/harness/inputs/deploy_app.yml
  register: result

- name: Show execution id
  ansible.builtin.debug:
    var: result.execution_id
'''

RETURN = r'''
execution_id:
  description: UUID of the created pipeline execution.
  returned: success
  type: str
  sample: "k2Jd8sLwQXyZ0aBcDeFgHi"
response:
  description: Parsed JSON response returned by the Harness API.
  returned: success
  type: dict
  sample:
    status: SUCCESS
    data:
      planExecution:
        uuid: "k2Jd8sLwQXyZ0aBcDeFgHi"
msg:
  description: Informational message, or error message on failure.
  returned: check mode or failure
  type: str
  sample: "Would trigger Harness pipeline"
'''

from ansible.module_utils.basic import AnsibleModule, missing_required_lib
from ansible.module_utils.urls import open_url
import json
import os
import traceback
from urllib.parse import urlencode

try:
    import yaml
    HAS_YAML = True
    YAML_IMPORT_ERROR = None
except ImportError:
    HAS_YAML = False
    YAML_IMPORT_ERROR = traceback.format_exc()


def build_payload(module, params):
    """Return the YAML request body as bytes from inputs or inputs_file."""
    path = params.get('inputs_file')
    if path:
        if os.path.splitext(path)[1].lower() not in ('.yaml', '.yml'):
            module.fail_json(msg=f"inputs_file must have a .yaml or .yml extension: {path}")
        try:
            with open(path, 'r') as handle:
                text = handle.read()
        except (IOError, OSError) as e:
            module.fail_json(msg=f"Unable to read inputs_file {path}: {e}")
        try:
            yaml.safe_load(text)
        except yaml.YAMLError as e:
            module.fail_json(msg=f"inputs_file {path} is not valid YAML: {e}")
        return text.encode('utf-8')
    if params.get('inputs'):
        return yaml.safe_dump(params['inputs'], default_flow_style=False).encode('utf-8')
    return b''


def run_module():
    module_args = dict(
        apikey=dict(type='str', required=True, no_log=True),
        account_identifier=dict(type='str', required=True),
        org_identifier=dict(type='str', required=True),
        project_identifier=dict(type='str', required=True),
        pipeline_identifier=dict(type='str', required=True),
        branch=dict(type='str', required=False),
        inputs=dict(type='dict', required=False),
        inputs_file=dict(type='path', required=False),
        base_url=dict(type='str', required=False, default='https://app.harness.io/gateway'),
    )

    module = AnsibleModule(
        argument_spec=module_args,
        mutually_exclusive=[('inputs', 'inputs_file')],
        supports_check_mode=True
    )

    if not HAS_YAML:
        module.fail_json(msg=missing_required_lib('PyYAML'), exception=YAML_IMPORT_ERROR)

    params = module.params
    payload = build_payload(module, params)

    if module.check_mode:
        module.exit_json(changed=False, msg="Would trigger Harness pipeline")

    query = {
        'accountIdentifier': params['account_identifier'],
        'orgIdentifier': params['org_identifier'],
        'projectIdentifier': params['project_identifier'],
    }
    if params.get('branch'):
        query['branch'] = params['branch']
    url = (
        f"{params['base_url'].rstrip('/')}/pipeline/api/pipeline/execute/"
        f"{params['pipeline_identifier']}?{urlencode(query)}"
    )

    headers = {
        'x-api-key': params['apikey'],
        'Content-Type': 'application/yaml',
    }

    try:
        response = open_url(url, method='POST', headers=headers, data=payload)
        body = json.loads(response.read().decode('utf-8'))
    except Exception as e:
        module.fail_json(msg=f"Failed to execute Harness pipeline: {e}")

    module.exit_json(
        changed=True,
        execution_id=body.get('data', {}).get('planExecution', {}).get('uuid'),
        response=body,
    )


def main():
    run_module()


if __name__ == '__main__':
    main()

