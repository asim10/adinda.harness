# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function
__metaclass__ = type

from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest
import yaml

EXECUTION_ID = 'k2Jd8sLwQXyZ0aBcDeFgHi'
API_RESPONSE = {'status': 'SUCCESS', 'data': {'planExecution': {'uuid': EXECUTION_ID}}}

BASE_ARGS = {
    'apikey': 'secret-token',
    'account_identifier': 'acc1',
    'org_identifier': 'default',
    'project_identifier': 'proj1',
    'pipeline_identifier': 'deploy_app',
}


@pytest.fixture
def mod(load_module):
    return load_module('pipeline_execute')


@pytest.fixture
def open_url(mod, response):
    with patch.object(mod, 'open_url', return_value=response(API_RESPONSE)) as mocked:
        yield mocked


def args(**extra):
    merged = dict(BASE_ARGS)
    merged.update(extra)
    return merged


def sent_request(open_url):
    """Return the single open_url call as a namespace: url (parsed), query, headers, data, method."""
    open_url.assert_called_once()
    call = open_url.call_args
    parsed = urlparse(call.args[0])
    return SimpleNamespace(
        url=parsed,
        query=parse_qs(parsed.query),
        headers=call.kwargs['headers'],
        data=call.kwargs['data'],
        method=call.kwargs['method'],
    )


def test_missing_required_arguments_fails(mod, run_module, open_url):
    failed, result = run_module(mod, {'apikey': 'x'})
    assert failed
    assert 'missing required arguments' in result['msg']
    open_url.assert_not_called()


def test_success_without_inputs(mod, run_module, open_url):
    failed, result = run_module(mod, args())

    assert not failed
    assert result['changed'] is True
    assert result['execution_id'] == EXECUTION_ID
    assert result['response'] == API_RESPONSE

    req = sent_request(open_url)
    assert req.method == 'POST'
    assert req.url.netloc == 'app.harness.io'
    assert req.url.path == '/gateway/pipeline/api/pipeline/execute/deploy_app'
    assert req.query == {
        'accountIdentifier': ['acc1'],
        'orgIdentifier': ['default'],
        'projectIdentifier': ['proj1'],
    }
    assert req.headers['x-api-key'] == 'secret-token'
    assert req.headers['Content-Type'] == 'application/yaml'
    assert req.data == b''


def test_inputs_dict_is_sent_as_yaml(mod, run_module, open_url):
    inputs = {'pipeline': {'variables': [{'name': 'environment', 'type': 'String', 'value': 'staging'}]}}

    failed, result = run_module(mod, args(inputs=inputs))

    assert not failed, result
    req = sent_request(open_url)
    assert req.headers['Content-Type'] == 'application/yaml'
    assert yaml.safe_load(req.data.decode('utf-8')) == inputs


def test_branch_is_url_encoded(mod, run_module, open_url):
    failed, result = run_module(mod, args(branch='feature/x y'))

    assert not failed, result
    req = sent_request(open_url)
    assert req.query['branch'] == ['feature/x y']
    assert 'feature/x y' not in req.url.query


def test_custom_base_url_trailing_slash(mod, run_module, open_url):
    failed, result = run_module(mod, args(base_url='https://harness.example.com/gateway/'))

    assert not failed, result
    req = sent_request(open_url)
    assert req.url.netloc == 'harness.example.com'
    assert req.url.path == '/gateway/pipeline/api/pipeline/execute/deploy_app'


@pytest.mark.parametrize('filename', ['inputs.yaml', 'inputs.yml', 'INPUTS.YML'])
def test_inputs_file_is_sent_verbatim(mod, run_module, open_url, tmp_path, filename):
    content = "# runtime inputs\npipeline:\n  identifier: deploy_app\n  variables:\n    - name: env\n      value: prod\n"
    path = tmp_path / filename
    path.write_text(content)

    failed, result = run_module(mod, args(inputs_file=str(path)))

    assert not failed
    assert result['execution_id'] == EXECUTION_ID
    req = sent_request(open_url)
    assert req.headers['Content-Type'] == 'application/yaml'
    assert req.data.decode('utf-8') == content


def test_inputs_file_wrong_extension_fails(mod, run_module, open_url, tmp_path):
    path = tmp_path / 'inputs.json'
    path.write_text('{}')

    failed, result = run_module(mod, args(inputs_file=str(path)))

    assert failed
    assert '.yaml or .yml' in result['msg']
    open_url.assert_not_called()


def test_inputs_file_missing_fails(mod, run_module, open_url, tmp_path):
    failed, result = run_module(mod, args(inputs_file=str(tmp_path / 'missing.yml')))

    assert failed
    assert 'Unable to read inputs_file' in result['msg']
    open_url.assert_not_called()


def test_inputs_file_invalid_yaml_fails(mod, run_module, open_url, tmp_path):
    path = tmp_path / 'bad.yml'
    path.write_text('key: [unclosed\n')

    failed, result = run_module(mod, args(inputs_file=str(path)))

    assert failed
    assert 'not valid YAML' in result['msg']
    open_url.assert_not_called()


def test_inputs_and_inputs_file_are_mutually_exclusive(mod, run_module, open_url, tmp_path):
    path = tmp_path / 'inputs.yml'
    path.write_text('a: 1\n')

    failed, result = run_module(mod, args(inputs={'a': 1}, inputs_file=str(path)))

    assert failed
    assert 'mutually exclusive' in result['msg']
    open_url.assert_not_called()


def test_check_mode_does_not_call_api(mod, run_module, open_url):
    failed, result = run_module(mod, args(_ansible_check_mode=True))

    assert not failed
    assert result['changed'] is False
    assert result['msg'] == 'Would trigger Harness pipeline'
    open_url.assert_not_called()


def test_check_mode_still_validates_inputs_file(mod, run_module, open_url, tmp_path):
    path = tmp_path / 'bad.yml'
    path.write_text('key: [unclosed\n')

    failed, result = run_module(mod, args(inputs_file=str(path), _ansible_check_mode=True))

    assert failed
    assert 'not valid YAML' in result['msg']


def test_http_error_fails(mod, run_module):
    with patch.object(mod, 'open_url', side_effect=Exception('HTTP Error 401: Unauthorized')):
        failed, result = run_module(mod, args())

    assert failed
    assert 'Failed to execute Harness pipeline' in result['msg']
    assert '401' in result['msg']


def test_non_json_response_fails(mod, run_module, response):
    with patch.object(mod, 'open_url', return_value=response(b'<html>gateway error</html>')):
        failed, result = run_module(mod, args())

    assert failed
    assert 'Failed to execute Harness pipeline' in result['msg']


def test_response_without_execution_uuid_returns_none(mod, run_module, response):
    with patch.object(mod, 'open_url', return_value=response({'status': 'SUCCESS', 'data': {}})):
        failed, result = run_module(mod, args())

    assert not failed
    assert result['execution_id'] is None

