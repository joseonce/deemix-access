# -*- coding: utf-8 -*-
"""Soporte base de internacionalización para DeemixAccess."""

import builtins


def inicializar_i18n():
    """Instala _() global si no existe todavía."""
    if not hasattr(builtins, "_"):
        builtins._ = lambda texto: texto


inicializar_i18n()
