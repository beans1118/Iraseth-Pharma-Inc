"""Explicit signed developer enrollment/recovery. No startup execution or defaults."""
import argparse
import json
import secrets
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))
from developer_config import DeveloperSettings
from modules.developer_admin.bootstrap import bootstrap, verify_authorization
from modules.developer_admin.service import DeveloperService, DeveloperProblem
from modules.developer_admin.database_boundary import validate_database_access
from modules.accounts.transport import private_output
from pymongo import MongoClient


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--approval-file', required=True, type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--recover', action='store_true')
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--temporary-credentials', action='store_true',
                        help='Issue a ten-minute, single-use initial password for signed password/TOTP enrollment')
    parser.add_argument('--confirm-environment')
    args = parser.parse_args()
    try:
        settings = DeveloperSettings.from_environment()
        envelope = json.loads(args.approval_file.read_text(encoding='utf-8-sig'))
        temporary = secrets.token_urlsafe(24) if args.temporary_credentials else None
        verify_authorization(settings, envelope, 'developer_recovery' if args.recover else 'developer_bootstrap')
        if args.apply and (args.confirm_environment != settings.environment or args.output is None):
            raise ValueError('Apply requires exact environment confirmation and a new private capability output file')
        root = Path(__file__).resolve().parents[2]
        if args.output and args.output.resolve().is_relative_to(root) and not (
                settings.profile == 'local' and args.output.resolve().is_relative_to(root / 'test-results')):
            raise ValueError('Capability output must stay outside repository source; only disposable ignored test output is allowed locally')
        with MongoClient(settings.mongo_uri, serverSelectionTimeoutMS=5000, appname='iraseth-explicit-developer-bootstrap') as client:
            client.admin.command('ping')
            if settings.profile == 'local':
                from utils.disposable_mongo import disposable_endpoint
                endpoint = disposable_endpoint(settings.mongo_uri)
                if client.address != endpoint or client.admin.command('hello').get('hosts') != [f'{endpoint[0]}:{endpoint[1]}']:
                    raise ValueError('Refusing a non-isolated local bootstrap target')
            validate_database_access(client, settings)
            service = DeveloperService(client, settings)
            bootstrap(service, envelope, args.recover, apply=False, temporary_password=temporary)
            if args.apply:
                private_output(args.output, '')
                service.initialize_indexes()
                result = bootstrap(service, envelope, args.recover, apply=True, temporary_password=temporary)
                if temporary:
                    result['initial_password'] = temporary
                args.output.write_text(json.dumps(result), encoding='utf-8')
                print('Pending developer setup capability written to protected output. Complete the authorized authentication setup within ten minutes.')
            else:
                print('Authorization and target reviewed. No writes; explicit --apply is required.')
        return 0
    except (ValueError, DeveloperProblem) as exc:
        print('Developer bootstrap refused: ' + str(exc), file=sys.stderr)
    except Exception as exc:
        print('Developer bootstrap failed safely (' + type(exc).__name__ + '). No credential output or fallback.', file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
