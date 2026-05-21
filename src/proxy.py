"""
EZLife Tool - Browser Proxy Entry Point
Opens URLs in the currently selected browser.
"""
import sys
from core.logger import get_logger
from modules.browser.proxy import open_url

log = get_logger('proxy')


def main():
    url = sys.argv[1] if len(sys.argv) > 1 else "https://www.google.com"
    log.info(f"Abriendo URL: {url}")
    open_url(url)


if __name__ == '__main__':
    main()
