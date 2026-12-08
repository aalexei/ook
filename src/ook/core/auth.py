import logging
import bcrypt
from .exceptions import ResourceNotFoundException, ValidationException
from .sessions import delete_user_sessions

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify password against hashed password.
    """
    return bcrypt.checkpw(
        plain_password.encode("utf-8"),
        hashed_password.encode("utf-8"),
    )

def get_password_hash(password: str) -> str:
    """
    Hash password so hash can be stored.
    """
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

def verify_user(username, plain_password, G):
    """
    Verify password of user in G.
    """
    user = G.getUser(username)

    if user is not None:
        if user.get("disabled", False):
            logging.warning("Login attempt by disabled user '%s'", username)
        elif verify_password(plain_password, user["hashedpass"]):
            return username
        else:
            logging.warning("Incorrect password for username '%s'", username)

    else:
        logging.warning("Unknown username '%s'", username)

    return None

#
# User administration
#
def list_users(G):
    '''
    All User nodes, sorted by email
    '''
    return sorted(G.fetch('(n:User)'), key=lambda u: u.get('email', ''))

def add_user(G, email: str, name: str, password: str):
    '''
    Create a new user. The email is the login name and must be unique.
    '''
    email = email.strip()
    if not email:
        raise ValidationException("Email must not be empty")
    if not password:
        raise ValidationException("Password must not be empty")
    # bcrypt is deliberately slow: hash before taking the write lock
    hashedpass = get_password_hash(password)

    with G.transaction():
        if G.getUser(email) is not None:
            raise ValidationException(f"User '{email}' already exists")
        user = G.Node('User',
                      email=email,
                      name=name.strip(),
                      hashedpass=hashedpass,
                      disabled=False)
        user.save()
    return user

def set_password(G, email: str, password: str) -> int:
    '''
    Change a user's password and log out their existing sessions.
    Return the number of sessions ended.
    '''
    if not password:
        raise ValidationException("Password must not be empty")
    hashedpass = get_password_hash(password)

    with G.transaction():
        user = G.getUser(email)
        if user is None:
            raise ResourceNotFoundException(f"No user '{email}'")
        user['hashedpass'] = hashedpass
        user.save()
        return delete_user_sessions(G, email)

def delete_user(G, email: str) -> dict:
    '''
    Delete a user and end their sessions. The user's Spaces are kept but
    unlinked from the user. Return counts of sessions ended and spaces unlinked.
    '''
    with G.transaction():
        user = G.getUser(email)
        if user is None:
            raise ResourceNotFoundException(f"No user '{email}'")
        spaces = user.outN('n.kind = "Space"')
        user.delete(disconnect=True)
        sessions = delete_user_sessions(G, email)
    return {'sessions': sessions, 'spaces': len(spaces)}

def set_disabled(G, email: str, disabled: bool) -> int:
    '''
    Disable or re-enable a user. Disabling also logs out their sessions.
    Return the number of sessions ended.
    '''
    with G.transaction():
        user = G.getUser(email)
        if user is None:
            raise ResourceNotFoundException(f"No user '{email}'")
        user['disabled'] = disabled
        user.save()
        return delete_user_sessions(G, email) if disabled else 0
