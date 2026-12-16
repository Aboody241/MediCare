"""Both the button and its underlying action use the same policy."""
def can_view_setup(identity):
    return identity is not None and identity.role == "Admin"


def view_setup(auth):
    if not can_view_setup(auth.current):
        raise PermissionError("Administrator access required.")
    return "Demo setup: administrator access confirmed."
