from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    """
    Custom user model. Login is done with username + password.
    Defined from day one so it can be extended later without a painful migration.
    """

    class Meta:
        db_table = "users"