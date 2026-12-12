"""Browser channels are available consistently on Windows, macOS and Linux."""
from pathlib import Path


def browser_options(config,root):
    choice=config.get('browser','chromium')
    if choice not in ('edge','chrome','chromium'):
        raise ValueError('browser must be edge, chrome, or chromium')
    channel={'edge':'msedge','chrome':'chrome','chromium':'chromium'}[choice]
    suffix={'edge':'','chrome':'-chrome','chromium':'-chromium'}[choice]
    return str(Path(root)/('browser-profile'+suffix)),channel


def launch_browser(playwright, config, root, *, accept_downloads=True):
    """Use the existing Collect profile without disabling Chromium's sandbox."""
    directory, channel = browser_options(config, root)
    return playwright.chromium.launch_persistent_context(
        directory, channel=channel, headless=False, locale='zh-CN',
        chromium_sandbox=True, accept_downloads=accept_downloads,
    )
