#!/usr/bin/python
# -*- coding: utf-8 -*-

# (c) 2022 Thales Group. All rights reserved.
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r'''
---
module: pipeline_execution_info
short_description: Poll a Harness pipeline execution until it finishes
description:
  - Polls the status of a Harness pipeline execution through the Harness REST API.
  - Waits until the execution reaches a terminal status or the timeout expires.
  - Typically used after M(adinda.harness.pipeline_execute), using its C(execution_id).
author:
  - Asim Dinda (@asim10)
version_added: "1.0.0"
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
  execution_id:
    description: Plan execution ID (UUID) returned by M(adinda.harness.pipeline_execute).
    type: str
    required: true
  wait:
    description:
      - Wait for the execution to reach a terminal status.
      - When V(false), the current status is returned once without waiting.
    type: bool
    default: true
  timeout:
    description: Maximum time in seconds to wait for a terminal status.
    type: int
    default: 3600
  interval:
    description: Seconds to sleep between polls.
    type: int
    default: 10
  max_errors:
    description: Number of consecutive failed API calls tolerated before the module fails.
    type: int
    default: 3
  fail_on_status:
    description:
      - Fail the module when the execution finishes in a terminal status other than C(Success) or C(IgnoreFailed).
      - When V(false), the module succeeds and the caller inspects C(status).
    type: bool
    default: true
  base_url:
    description: Base URL of the Harness API gateway.
    type: str
    default: https://app.harness.io/gateway
notes:
  - The module is read-only, never reports C(changed), and runs normally in check mode.
  - Statuses are compared case-insensitively.
'''

EXAMPLES = r'''
- name: Start a pipeline
  adinda.harness.pipeline_execute:
    apikey: "{{ harness_api_key }}"
    account_identifier: "AbCdEf123456"
    org_identifier: "default"
    project_identifier: "my_project"
    pipeline_identifier: "deploy_app"
  register: run

- name: Wait for the pipeline to finish
  adinda.harness.pipeline_execution_info:
    apikey: "{{ harness_api_key }}"
    account_identifier: "AbCdEf123456"
    org_identifier: "default"
    project_identifier: "my_project"
    execution_id: "{{ run.execution_id }}"
    timeout: 1800
    interval: 15
  register: result

- name: Check status once without waiting or failing
  adinda.harness.pipeline_execution_info:
    apikey: "{{ harness_api_key }}"
    account_identifier: "AbCdEf123456"
    org_identifier: "default"
    project_identifier: "my_project"
    execution_id: "{{ run.execution_id }}"
    wait: false
    fail_on_status: false
  register: snapshot

- name: Show status
  ansible.builtin.debug:
    msg: "{{ result.status }} after {{ result.elapsed }}s"
'''

RETURN = r'''
execution_id:
  description: The execution ID that was polled.
  returned: always
  type: str
  sample: "k2Jd8sLwQXyZ0aBcDeFgHi"
status:
  description: Last observed status of the execution.
  returned: success or terminal failure
  type: str
  sample: "Success"
finished:
  description: Whether the execution reached a terminal status.
  returned: success or terminal failure
  type: bool
  sample: true
elapsed:
  description: Seconds spent polling.
  returned: always
  type: int
  sample: 95
polls:
  description: Number of API calls made.
  returned: always
  type: int
  sample: 7
response:
  description: The C(pipelineExecutionSummary) object from the last Harness API response.
  returned: success or terminal failure
  type: dict
  sample:
    name: "deploy_app"
    status: "Success"
    runSequence: 12
msg:
  description: Error or timeout message.
  returned: failure
  type: str
  sample: "Timed out after 3600s waiting for execution; last status: Running"
'''

import json
import time
from urllib.parse import urlencode, quote

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.urls import open_url

TERMINAL_STATUSES = frozenset(s.upper() for s in (
    'Success', 'IgnoreFailed', 'Failed', 'Aborted', 'Expired', 'Errored',
    'ApprovalRejected', 'FreezeFailed', 'AbortedByFreeze',
))
OK_STATUSES = frozenset(('SUCCESS', 'IGNOREFAILED'))


def build_url(params):
    query = urlencode({
        'accountIdentifier': params['account_identifier'],
        'orgIdentifier': params['org_identifier'],
        'projectIdentifier': params['project_identifier'],
    })
    return (
        f"{params['base_url'].rstrip('/')}/pipeline/api/pipelines/execution/v2/"
        f"{quote(params['execution_id'], safe='')}?{query}"
    )


def get_summary(url, headers):
    """Return the pipelineExecutionSummary dict; raises on HTTP or parse errors."""
    response = open_url(url, method='GET', headers=headers)
    body = json.loads(response.read().decode('utf-8'))
    summary = (body.get('data') or {}).get('pipelineExecutionSummary')
    if not summary:
        raise ValueError("response has no data.pipelineExecutionSummary")
    return summary


def run_module():
    module_args = dict(
        apikey=dict(type='str', required=True, no_log=True),
        account_identifier=dict(type='str', required=True),
        org_identifier=dict(type='str', required=True),
        project_identifier=dict(type='str', required=True),
        execution_id=dict(type='str', required=True),
        wait=dict(type='bool', default=True),
        timeout=dict(type='int', default=3600),
        interval=dict(type='int', default=10),
        max_errors=dict(type='int', default=3),
        fail_on_status=dict(type='bool', default=True),
        base_url=dict(type='str', default='https://app.harness.io/gateway'),
    )

    module = AnsibleModule(argument_spec=module_args, supports_check_mode=True)
    params = module.params

    if params['timeout'] < 0 or params['interval'] < 1 or params['max_errors'] < 1:
        module.fail_json(msg="timeout must be >= 0, interval >= 1 and max_errors >= 1")

    url = build_url(params)
    headers = {'x-api-key': params['apikey'], 'Accept': 'application/json'}

    start = time.monotonic()
    polls = 0
    errors = 0
    summary = None
    status = None

    while True:
        polls += 1
        try:
            summary = get_summary(url, headers)
            errors = 0
            status = str(summary.get('status', 'Unknown'))
        except Exception as e:
            errors += 1
            if errors >= params['max_errors']:
                module.fail_json(
                    msg=f"Failed to poll Harness execution ({errors} consecutive errors): {e}",
                    execution_id=params['execution_id'], polls=polls,
                    elapsed=int(time.monotonic() - start),
                )

        finished = status is not None and status.upper() in TERMINAL_STATUSES
        elapsed = int(time.monotonic() - start)
        result = dict(
            changed=False,
            execution_id=params['execution_id'],
            status=status,
            finished=finished,
            elapsed=elapsed,
            polls=polls,
            response=summary,
        )

        if finished:
            if params['fail_on_status'] and status.upper() not in OK_STATUSES:
                module.fail_json(msg=f"Pipeline execution finished with status: {status}", **result)
            module.exit_json(**result)

        if not params['wait'] and status is not None:
            module.exit_json(**result)

        if time.monotonic() - start + params['interval'] > params['timeout']:
            module.fail_json(
                msg=f"Timed out after {params['timeout']}s waiting for execution; last status: {status}",
                **result
            )
        time.sleep(params['interval'])


def main():
    run_module()


if __name__ == '__main__':
    main()
