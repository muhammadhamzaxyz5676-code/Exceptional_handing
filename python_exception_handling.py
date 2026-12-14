import contextlib
import functools
import json
import logging
import os
import sys
import tempfile
import time
import traceback

logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
log = logging.getLogger("exceptions_demo")


def section(title):
    print(f"\n{'=' * 64}\n{title}\n{'=' * 64}")


def basic_try_except():
    try:
        result = 10 / 0
    except ZeroDivisionError as e:
        print(f"  Caught ZeroDivisionError: {e}")


def parse_and_divide(value):
    try:
        number = int(value)
        return 100 / number
    except ValueError:
        print(f"  {value!r}: not an integer")
    except ZeroDivisionError:
        print(f"  {value!r}: cannot divide by zero")
    except TypeError as e:
        print(f"  {value!r}: wrong type ({e})")
    return None


def read_file_else_finally(path):
    handle = None
    try:
        handle = open(path, encoding="utf-8")
    except FileNotFoundError:
        print(f"  File not found: {path}")
    else:
        print(f"  Opened {os.path.basename(path)}: {len(handle.read())} characters")
    finally:
        if handle is not None:
            handle.close()


def might_fail():
    raise RuntimeError("something unexpected happened")


def catch_broadly():
    try:
        might_fail()
    except Exception:
        log.exception("Unexpected failure")


def load_config_then_reraise():
    try:
        with open("missing_config.ini", encoding="utf-8"):
            pass
    except OSError:
        log.warning("Config load failed; passing the error up")
        raise


class AppError(Exception):
    def __init__(self, message, code=500):
        super().__init__(message)
        self.code = code


class ValidationError(AppError):
    def __init__(self, message):
        super().__init__(message, code=400)


class NotFoundError(AppError):
    def __init__(self, message):
        super().__init__(message, code=404)


class ConfigError(AppError):
    pass


USERS = {1: "Alice"}


def find_user(user_id):
    if not isinstance(user_id, int):
        raise ValidationError(f"user_id must be an int, got {type(user_id).__name__}")
    if user_id not in USERS:
        raise NotFoundError(f"user {user_id} does not exist")
    return USERS[user_id]


def custom_exceptions_demo():
    for user_id in ["x", 1, 2]:
        try:
            print(f"  Found: {find_user(user_id)}")
        except ValidationError as e:
            print(f"  Validation error ({e.code}): {e}")
        except AppError as e:
            print(f"  Application error ({e.code}): {e}")


CONFIG = {"debug": "true"}


def get_setting(key):
    try:
        return CONFIG[key]
    except KeyError as e:
        raise ConfigError(f"missing setting '{key}'") from e


def exception_chaining_demo():
    try:
        get_setting("port")
    except ConfigError as e:
        print(f"  {e}")
        print(f"  Original cause: {e.__cause__!r}")


def inspect_exception_attributes():
    try:
        json.loads("{bad json}")
    except json.JSONDecodeError as e:
        print(f"  msg={e.msg!r}, line={e.lineno}, column={e.colno}, position={e.pos}")


def retry(max_attempts=3, base_delay=0.5, exceptions=(Exception,)):
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    if attempt == max_attempts:
                        log.error("%s failed after %d attempts", func.__name__, attempt)
                        raise
                    delay = base_delay * 2 ** (attempt - 1)
                    log.warning("%s attempt %d failed (%s); retrying in %.2fs",
                                func.__name__, attempt, e, delay)
                    time.sleep(delay)
        return wrapper
    return decorator


attempts_seen = []


@retry(max_attempts=4, base_delay=0.1, exceptions=(ConnectionError,))
def flaky_service():
    attempts_seen.append(1)
    if len(attempts_seen) < 3:
        raise ConnectionError("temporary outage")
    return "response OK"


def retry_demo():
    result = flaky_service()
    print(f"  Result: {result!r} after {len(attempts_seen)} attempts")


@contextlib.contextmanager
def temp_resource(name):
    print(f"  open {name}")
    try:
        yield name
    except Exception as e:
        print(f"  error inside block ({e!r}); rolling back")
        raise
    finally:
        print(f"  close {name}")


class QuietZeroDivision:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, tb):
        if exc_type is ZeroDivisionError:
            print("  __exit__ suppressed ZeroDivisionError")
            return True
        return False


def context_manager_demo():
    with temp_resource("database connection"):
        print("  working...")
    try:
        with temp_resource("file handle"):
            raise ValueError("bad data")
    except ValueError as e:
        print(f"  Caller received: {e}")
    with QuietZeroDivision():
        1 / 0
    print("  Execution continues after suppression")


def suppress_demo():
    with contextlib.suppress(FileNotFoundError):
        os.remove("nonexistent_file.tmp")
    print("  Removed (or it did not exist). No error raised.")


def eafp_lookup(data, key):
    try:
        return data[key]
    except KeyError:
        return None


def lbyl_lookup(data, key):
    if key in data:
        return data[key]
    return None


def eafp_vs_lbyl_demo():
    data = {"a": 1}
    print(f"  EAFP: {eafp_lookup(data, 'a')}, {eafp_lookup(data, 'z')}")
    print(f"  LBYL: {lbyl_lookup(data, 'a')}, {lbyl_lookup(data, 'z')}")


def exception_groups_demo():
    try:
        raise ExceptionGroup(
            "batch failed",
            [ValueError("bad value"), TypeError("bad type"), ValueError("another value")],
        )
    except* ValueError as eg:
        print(f"  ValueErrors: {[str(e) for e in eg.exceptions]}")
    except* TypeError as eg:
        print(f"  TypeErrors: {[str(e) for e in eg.exceptions]}")


def add_note_demo():
    try:
        try:
            raise RuntimeError("payment gateway unavailable")
        except RuntimeError as e:
            e.add_note("while processing order #42")
            raise
    except RuntimeError as e:
        print(f"  Notes attached: {e.__notes__}")


def finally_runs_before_return():
    def f():
        try:
            return "from try"
        finally:
            print("  finally ran before the function returned")

    print(f"  result: {f()!r}")


def generator_cleanup_demo():
    def numbers():
        try:
            yield from range(5)
        finally:
            print("  generator cleanup ran")

    gen = numbers()
    print(f"  got {next(gen)} and {next(gen)}")
    gen.close()


def safe_read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        log.error("File not found: %s", path)
    except PermissionError:
        log.error("Permission denied: %s", path)
    except json.JSONDecodeError as e:
        log.error("Bad JSON in %s (line %d, column %d): %s", path, e.lineno, e.colno, e.msg)
    except UnicodeDecodeError as e:
        log.error("Encoding problem in %s: %s", path, e)
    except OSError as e:
        log.error("OS error reading %s: %s", path, e)
    return None


def safe_read_json_demo():
    safe_read_json("no_such_file.json")
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
        tmp.write("{ broken")
    try:
        safe_read_json(tmp.name)
    finally:
        os.remove(tmp.name)


def parse_age(value):
    try:
        age = int(value)
    except (TypeError, ValueError) as e:
        raise ValidationError(f"age must be a whole number, got {value!r}") from e
    if not 0 <= age <= 150:
        raise ValidationError(f"age {age} is out of range")
    return age


def validation_demo():
    for value in ["25", "abc", "200"]:
        try:
            print(f"  Valid age: {parse_age(value)}")
        except AppError as e:
            print(f"  Rejected ({e.code}): {e}")


def traceback_and_assert_demo():
    try:
        _ = {}["missing"]
    except KeyError:
        last_line = traceback.format_exc().strip().splitlines()[-1]
        print(f"  Formatted traceback ends with: {last_line}")

    try:
        assert 1 + 1 == 3, "arithmetic check failed"
    except AssertionError as e:
        print(f"  AssertionError: {e}")


def main():
    section("1. Basic try/except");                       basic_try_except()
    section("2. Multiple except clauses")
    for value in ["abc", "0", None, "5"]:
        print(f"  parse_and_divide({value!r}) -> {parse_and_divide(value)}")
    section("3. else and finally");                       read_file_else_finally("no_such.txt")
    print("  Now reading this script itself:")
    read_file_else_finally(__file__)
    section("4. Catching broadly");                       catch_broadly()
    section("5. Re-raising")
    try:
        load_config_then_reraise()
    except OSError as e:
        print(f"  Re-raised to caller: {type(e).__name__}")
    section("6. Custom exceptions");                      custom_exceptions_demo()
    section("7. Exception chaining");                     exception_chaining_demo()
    section("8. Exception attributes");                   inspect_exception_attributes()
    section("9. Retry with backoff");                     retry_demo()
    section("10. Context managers");                      context_manager_demo()
    section("11. contextlib.suppress");                   suppress_demo()
    section("12. EAFP vs LBYL");                          eafp_vs_lbyl_demo()
    section("13. Exception groups (3.11+)");              exception_groups_demo()
    section("14. add_note (3.11+)");                      add_note_demo()
    section("15. finally and generators")
    finally_runs_before_return()
    generator_cleanup_demo()
    section("16. Safe file and JSON handling");           safe_read_json_demo()
    section("17. Validation");                            validation_demo()
    section("18. traceback and assert");                  traceback_and_assert_demo()


if __name__ == "__main__":
    if sys.version_info < (3, 11):
        sys.exit("This file requires Python 3.11 or newer.")
    try:
        main()
    except KeyboardInterrupt:
        print("\nInterrupted by user. Exiting.")
        sys.exit(130)
    except Exception:
        log.exception("Unhandled error at top level")
        sys.exit(1)
