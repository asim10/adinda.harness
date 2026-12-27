#!/usr/bin/python
# -*- coding: utf-8 -*-

# (c) 2022 Thales Group. All rights reserved.
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r'''
---
module: pipeline_execute
short_description: Harness Pipeline Execute module.
description:
  - Executes a Harness pipeline.
author:
  - Asim Dinda (@asim10)
version_added: "1.0.0"
options:
  firstname:
    description: The first name of the user.
    type: str
    required: true
  lastname:
    description: The last name of the user.
    type: str
    required: true
  age:
    description: The age of the user.
    type: int
    required: true
  profession:
    description: The profession of the user.
    type: str
    required: true
'''

EXAMPLES = r'''
- name: Test hello_world module with valid data
  adinda.test.hello_world:
    firstname: "Adinda"
    lastname: "Test"
    age: 25
    profession: "Engineer"
  register: result

- debug:
    var: result.user_data
'''

RETURN = r'''
user_data:
    description: The dictionary containing user info.
    returned: always
    type: dict
    sample:
        firstname: "Adinda"
        lastname: "Test"
        age: 25
        profession: "Engineer"
'''

# import required Python libraries as well as required Ansible core modules

# import os
# import requests
# import urllib3
# import json
# import ast
# import re

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.urls import open_url
import json

def run_module():
    module_args = dict(
        apikey=dict(type='str', required=True, no_log=True),
        account_identifier=dict(type='str', required=True),
        org_identifier=dict(type='str', required=True),
        project_identifier=dict(type='str', required=True),
        pipeline_identifier=dict(type='str', required=True),
        branch=dict(type='str', required=False),
        inputs=dict(type='dict', required=False, default={}),
        base_url=dict(type='str', required=False, default='https://app.harness.io/gateway'),
    )

    module = AnsibleModule(
        argument_spec=module_args,
        supports_check_mode=True
    )

    if module.check_mode:
        module.exit_json(changed=False, msg="Would trigger Harness pipeline")

    params = module.params
    url =(
        f"{params['base_url'].rstrip('/')}/pipeline/api/pipelines/{params['account_identifier']}/"
        f"{params['pipeline_identifier']}"
        f"?accountIdentifier={params['account_identifier']}"
        f"&orgIdentifier={params['org_identifier']}"
        f"&projectIdentifier={params['project_identifier']}"
    )
    if params.get('branch'):
        url += f"&branch={params['branch']}"

    headers = {
        'x-api-key': params['apikey'],
        'Content-Type': 'application/json',
    }
    payload = json.dumps(params['inputs']).encode('utf-8')

    try:
        response = open_url(url, method='POST', headers=headers, data=payload)
        body = response.read().decode('utf-8')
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