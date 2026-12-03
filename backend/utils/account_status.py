"""Pure account-state check shared by login and every authenticated request."""


def account_active(user):
    return bool(user and user.get('is_active') is not False and not user.get('disabled')
                and not user.get('deleted_at') and not user.get('deleted')
                and user.get('status', 'active') == 'active'
                and user.get('activation_pending') is not True)
