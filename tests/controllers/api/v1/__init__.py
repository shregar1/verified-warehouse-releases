"""Expose the public interface of tests.controllers.api.v1.

Use this package to group the tests for controllers.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for tests.controllers.api.v1.
    test_create_controller.py: Test create controller behavior.
    test_health_controller.py: Test health controller behavior.
    test_identity_controller.py: Test identity controller behavior.
    test_login_controller.py: Test login controller behavior.
    test_logout_controller.py: Test logout controller behavior.
    test_product_controller.py: Test product controller behavior.
    test_products_controller.py: Test products controller behavior.
    test_refresh_controller.py: Test refresh controller behavior.
    test_release_fetch_controller.py: Test release fetch controller behavior.
    test_remove_controller.py: Test remove controller behavior.
    test_server.py: Test server behavior.

Example:
    None.
"""

from tests.controllers.api.v1.abstraction import IV1ControllerTest

__all__ = ["IV1ControllerTest"]
