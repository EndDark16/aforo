"""Attendance owns no tables: it changes bookings, sessions and members through their services.

This module exists to keep the layer layout uniform; all persistence goes through
``bookings``, ``catalog``, ``credits`` and ``studios`` service functions.
"""
