import os
import json
import re

from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.edge.options import Options
from selenium.webdriver.common.by import By

from security.permissions import permissions
from tools.tor_browser import TorBrowser, TorBrowserError


os.environ.setdefault("SE_AVOID_STATS", "true")


class BrowserError(RuntimeError):
    pass


class BrowserSession:
    MAX_TEXT_LENGTH = 20_000
    MAX_CONTROLS = 100
    PAGE_TIMEOUT_SECONDS = 30
    CONTROL_SELECTOR = (
        "button, [role='button'], [role='tab'], "
        "input[type='button'], input[type='submit']"
    )
    HIGH_IMPACT_CONTROL = re.compile(
        r"\b(?:buy|sell|trade|order|pay|purchase|checkout|send|submit|"
        r"confirm|delete|remove|withdraw|transfer|install|uninstall|"
        r"subscribe|sign\s?in|log\s?in|download|accept|agree)\b",
        re.IGNORECASE,
    )
    BLOCKED_URL_PATTERNS = [
        "*://localhost/*",
        "*://*.localhost/*",
        "*://127.*/*",
        "*://10.*/*",
        "*://192.168.*/*",
        "*://169.254.*/*",
        "*://172.16.*/*",
        "*://172.17.*/*",
        "*://172.18.*/*",
        "*://172.19.*/*",
        "*://172.20.*/*",
        "*://172.21.*/*",
        "*://172.22.*/*",
        "*://172.23.*/*",
        "*://172.24.*/*",
        "*://172.25.*/*",
        "*://172.26.*/*",
        "*://172.27.*/*",
        "*://172.28.*/*",
        "*://172.29.*/*",
        "*://172.30.*/*",
        "*://172.31.*/*",
        "*://[::1]/*",
        "*://[fc*/*",
        "*://[fd*/*",
        "*://[fe80:*/*",
    ]

    def __init__(self, tor_browser=None):
        self.tor_browser = tor_browser or TorBrowser()

    @staticmethod
    def _validate_mode(mode):
        if mode not in {"regular", "tor"}:
            raise ValueError("Browser mode must be 'regular' or 'tor'.")

    def _create_driver(self, mode):
        self._validate_mode(mode)

        options = Options()
        options.add_argument("--headless=new")
        options.add_argument("--disable-gpu")
        options.add_argument("--incognito")
        if mode == "tor":
            try:
                self.tor_browser._check_proxy()
            except TorBrowserError as error:
                raise BrowserError(f"Tor proxy unavailable: {error}") from error
            options.add_argument(
                f"--proxy-server=socks5://127.0.0.1:{self.tor_browser.port}"
            )

        driver = webdriver.Edge(options=options)
        try:
            driver.set_page_load_timeout(self.PAGE_TIMEOUT_SECONDS)
            driver.execute_cdp_cmd("Network.enable", {})
            driver.execute_cdp_cmd(
                "Network.setBlockedURLs",
                {"urls": self.BLOCKED_URL_PATTERNS},
            )
            driver.execute_cdp_cmd(
                "Browser.setDownloadBehavior",
                {"behavior": "deny"},
            )
            return driver
        except Exception as error:
            driver.quit()
            raise BrowserError(
                f"Could not prepare {mode} browser: {error}"
            ) from error

    def _page_result(self, driver, mode):
        try:
            final_url = TorBrowser._validate_url(driver.current_url)
        except ValueError as error:
            raise BrowserError(str(error)) from error
        text = driver.execute_script(
            "return document.body ? document.body.innerText : '';"
        )
        return {
            "url": final_url,
            "text": str(text or "")[:self.MAX_TEXT_LENGTH],
            "mode": mode,
        }

    @staticmethod
    def _validate_page_url(url):
        try:
            return TorBrowser._validate_url(url)
        except ValueError as error:
            raise BrowserError(str(error)) from error

    def read_page(self, url, mode="regular"):
        self._validate_mode(mode)
        url = self._validate_page_url(url)
        driver = None
        try:
            driver = self._create_driver(mode)
            driver.get(url)
            return self._page_result(driver, mode)
        except BrowserError:
            raise
        except Exception as error:
            raise BrowserError(
                f"Could not read page through {mode} browser: {error}"
            ) from error
        finally:
            if driver is not None:
                driver.quit()

    def follow_link(self, url, link_text, mode="regular"):
        self._validate_mode(mode)
        url = self._validate_page_url(url)
        if not isinstance(link_text, str) or not link_text.strip():
            raise ValueError("Link text must not be empty.")
        if len(link_text) > 200:
            raise ValueError("Link text must be 200 characters or fewer.")

        driver = None
        try:
            driver = self._create_driver(mode)
            driver.get(url)
            match = next(
                (
                    link for link in driver.find_elements(By.CSS_SELECTOR, "a[href]")
                    if link_text.strip().casefold()
                    in (link.text or "").strip().casefold()
                ),
                None,
            )
            if match is None:
                raise BrowserError(f"No link matched '{link_text.strip()}'.")

            target_url = self._validate_page_url(match.get_attribute("href"))
            driver.get(target_url)
            return self._page_result(driver, mode)
        except BrowserError:
            raise
        except Exception as error:
            raise BrowserError(
                f"Could not follow link through {mode} browser: {error}"
            ) from error
        finally:
            if driver is not None:
                driver.quit()

    def _visible_controls(self, driver):
        controls = []
        inaccessible = 0
        for element in driver.find_elements(By.CSS_SELECTOR, self.CONTROL_SELECTOR):
            try:
                if not element.is_displayed():
                    continue
                label = (
                    element.get_attribute("aria-label")
                    or element.get_attribute("title")
                    or element.text
                    or element.get_attribute("value")
                    or ""
                ).strip()
                if not label:
                    continue
                role = (
                    element.get_attribute("role")
                    or element.tag_name
                    or "control"
                ).casefold()
                control_type = (
                    element.get_attribute("type") or ""
                ).casefold()
                inside_form = bool(driver.execute_script(
                    "return !!arguments[0].closest('form');",
                    element,
                ))
                controls.append({
                    "element": element,
                    "label": label[:200],
                    "role": role,
                    "type": control_type,
                    "inside_form": inside_form,
                    "enabled": bool(element.is_enabled()),
                })
                if len(controls) >= self.MAX_CONTROLS:
                    break
            except WebDriverException:
                inaccessible += 1
        return controls, inaccessible

    def inspect_controls(self, url, mode="regular"):
        self._validate_mode(mode)
        url = self._validate_page_url(url)
        driver = None
        try:
            driver = self._create_driver(mode)
            driver.get(url)
            page = self._page_result(driver, mode)
            controls, inaccessible = self._visible_controls(driver)
            if inaccessible:
                raise BrowserError(
                    f"Could not verify {inaccessible} website control(s); "
                    "refusing to report an incomplete control list."
                )
            return {
                **page,
                "controls": [
                    {
                        "label": item["label"],
                        "role": item["role"],
                        "enabled": item["enabled"],
                        "inside_form": item["inside_form"],
                    }
                    for item in controls
                ],
                "inaccessible_controls": inaccessible,
            }
        except BrowserError:
            raise
        except Exception as error:
            raise BrowserError(
                f"Could not inspect website controls in {mode} mode: {error}"
            ) from error
        finally:
            if driver is not None:
                driver.quit()

    def click_control(self, url, label, mode="regular"):
        self._validate_mode(mode)
        url = self._validate_page_url(url)
        if not isinstance(label, str) or not label.strip():
            raise ValueError("An exact visible button or tab label is required.")
        label = label.strip()
        if len(label) > 200:
            raise ValueError("Control label must be 200 characters or fewer.")
        if self.HIGH_IMPACT_CONTROL.search(label):
            raise BrowserError(
                "This control label indicates a consequential action and is blocked."
            )

        driver = None
        try:
            driver = self._create_driver(mode)
            driver.get(url)
            before_url = self._page_result(driver, mode)["url"]
            controls, inaccessible = self._visible_controls(driver)
            if inaccessible:
                raise BrowserError(
                    "Could not verify every visible control on the page."
                )
            matches = [
                item for item in controls
                if item["label"].casefold() == label.casefold()
            ]
            if not matches:
                raise BrowserError(
                    f"No visible button or tab exactly matched '{label}'."
                )
            if len(matches) > 1:
                raise BrowserError(
                    f"More than one visible control matched '{label}'. "
                    "Use a unique exact label."
                )
            candidate = matches[0]
            if candidate["inside_form"] or candidate["type"] == "submit":
                raise BrowserError(
                    "Form controls are not submitted by browser automation."
                )
            if not candidate["enabled"]:
                raise BrowserError(f"The website control '{label}' is disabled.")
        except (BrowserError, ValueError):
            raise
        except Exception as error:
            raise BrowserError(
                f"Could not inspect the requested website control: {error}"
            ) from error
        finally:
            if driver is not None:
                driver.quit()

        plan = {
            "goal": f"Click the '{label}' control on {before_url}",
            "steps": [{
                "action": "web_click",
                "target": json.dumps({
                    "url": before_url,
                    "label": label,
                    "mode": mode,
                }),
            }],
        }
        if not permissions.confirm_plan(plan):
            return {
                "url": before_url,
                "text": "Cancelled. The website control was not clicked.",
                "mode": mode,
            }

        driver = None
        try:
            driver = self._create_driver(mode)
            driver.get(url)
            current_url = self._page_result(driver, mode)["url"]
            if current_url != before_url:
                raise BrowserError(
                    "The website redirected to a different page after approval; "
                    "the control was not clicked."
                )
            controls, inaccessible = self._visible_controls(driver)
            if inaccessible:
                raise BrowserError(
                    "Could not verify every visible control after approval."
                )
            matches = [
                item for item in controls
                if item["label"].casefold() == label.casefold()
            ]
            if (
                len(matches) != 1
                or matches[0]["inside_form"]
                or matches[0]["type"] == "submit"
                or not matches[0]["enabled"]
            ):
                raise BrowserError(
                    "The website control changed after approval; it was not clicked."
                )
            matches[0]["element"].click()
            return self._page_result(driver, mode)
        except BrowserError:
            raise
        except Exception as error:
            raise BrowserError(
                f"Could not click website control '{label}': {error}"
            ) from error
        finally:
            if driver is not None:
                driver.quit()
