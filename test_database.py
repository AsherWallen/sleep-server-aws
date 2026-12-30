"""Unit tests for database.py module."""

from unittest.mock import patch, MagicMock
import database


def test_make_connection_sets_patient_collection():
    """Test that make_connection initializes patient_collection.

    Verifies that after calling make_connection, the global
    patient_collection variable is set and not None.

    Returns:
        None
    """
    with patch("database.MongoClient") as mock_client:
        mock_db = MagicMock()
        mock_client.return_value.admin.command.return_value = True
        mock_client.return_value.__getitem__.return_value = mock_db
        mock_db.__getitem__.return_value = MagicMock()

        database.make_connection("mongodb://fake_uri")

        assert database.patient_collection is not None


def test_make_connection_sets_database():
    """Test that make_connection initializes the database variable.

    Verifies that after calling make_connection, the global
    database variable is set and not None.

    Returns:
        None
    """
    with patch("database.MongoClient") as mock_client:
        mock_db = MagicMock()
        mock_client.return_value.admin.command.return_value = True
        mock_client.return_value.__getitem__.return_value = mock_db

        database.make_connection("mongodb://fake_uri")

        assert database.database is not None


def test_make_connection_sets_client():
    """Test that make_connection initializes the client variable.

    Verifies that after calling make_connection, the global
    client variable is set and not None.

    Returns:
        None
    """
    with patch("database.MongoClient") as mock_client:
        mock_client.return_value.admin.command.return_value = True

        database.make_connection("mongodb://fake_uri")

        assert database.client is not None


def test_make_connection_uses_correct_database_name():
    """Test that make_connection connects to the correct database.

    Verifies that make_connection accesses the final_project
    database by name from the MongoDB client.

    Returns:
        None
    """
    with patch("database.MongoClient") as mock_client:
        mock_client.return_value.admin.command.return_value = True
        mock_db = MagicMock()
        mock_client.return_value.__getitem__.return_value = mock_db

        database.make_connection("mongodb://fake_uri")

        mock_client.return_value.__getitem__.assert_called_with(
            "final_project"
        )
