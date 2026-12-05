import logging
import bcrypt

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
        if verify_password(plain_password, user["hashedpass"]):
            return username
        else:
            logging.warning("Incorrect password for username '%s'", username)

    else:
        logging.warning("Unknown username '%s'", username)

    return None
