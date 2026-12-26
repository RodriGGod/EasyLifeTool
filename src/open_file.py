"""
EZLife Tool - File Opener Entry Point (EZLife_Open.exe)
Opens a file with the app currently selected for its category.

    EZLife_Open.exe <file>         open the file
    EZLife_Open.exe --unregister   remove EZLife's file-type registration (uninstall)
"""
import sys
from core.logger import get_logger

log = get_logger('opener')


def main():
    if len(sys.argv) < 2:
        return

    if sys.argv[1] == '--unregister':
        from core import file_assoc
        file_assoc.unregister_all()
        log.info("Registro de tipos de archivo eliminado")
        return

    from modules.opener import open_file
    open_file(sys.argv[1])


if __name__ == '__main__':
    main()
