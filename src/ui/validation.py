"""
Validation of the data the configuration UI sends to Python.
"""
from modules.categories import get_category, is_valid_target_path


def build_updates(categorias):
    """
    Validate what the UI sends and turn it into config updates.

    Returns:
        (updates, error): updates is {cat_id: {"atajo", "activos", "indice"}};
        error is a message for the user, or None.
    """
    if not isinstance(categorias, dict):
        return None, "INVALID DATA"

    updates = {}
    atajos_en_uso = {}
    for cat_id, ajustes in categorias.items():
        cat = get_category(cat_id)
        if cat is None or not isinstance(ajustes, dict):
            continue

        atajo = str(ajustes.get("atajo") or cat["atajo"]).strip().lower()
        activos = []
        for t in ajustes.get("activos") or []:
            ruta = t.get("ruta") if isinstance(t, dict) else None
            if not is_valid_target_path(ruta, check_exists=False):
                return None, f"{cat['nombre'].upper()}: INVALID APP {ruta!r}"
            activos.append({"nombre": str(t.get("nombre") or ""), "ruta": ruta})

        if activos:
            if atajo in atajos_en_uso:
                return None, (
                    f"SAME SHORTCUT ({atajo}) FOR "
                    f"{atajos_en_uso[atajo].upper()} AND {cat['nombre'].upper()}"
                )
            atajos_en_uso[atajo] = cat["nombre"]

        # The rotation restarts at the first app, as it always did on save.
        updates[cat_id] = {"atajo": atajo, "activos": activos, "indice": 0}

    return updates, None
