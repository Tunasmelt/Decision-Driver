"""Retries Google revocations that failed during account deletion: python -m howsure.jobs.google_revoke"""

from howsure.flows import account


def main() -> None:
    account.retry_google_revocations()


if __name__ == "__main__":
    main()
