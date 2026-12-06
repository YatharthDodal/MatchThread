"""Optional end-to-end checks. Start MatchThread first, then run with Selenium and Chrome."""
import os
from pathlib import Path
import time

from selenium import webdriver
from selenium.common.exceptions import StaleElementReferenceException
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select, WebDriverWait


def browser():
    opts=webdriver.ChromeOptions()
    for arg in ("--headless=new","--disable-gpu","--no-first-run","--disable-background-networking","--disable-extensions"):
        opts.add_argument(arg)
    opts.add_argument("--window-size=1440,1000")
    return webdriver.Chrome(service=Service(os.getenv("CHROMEDRIVER") or None),options=opts)


def run():
    url=os.getenv("MATCHTHREAD_URL","http://127.0.0.1:8000")
    d=browser()
    wait=WebDriverWait(d,8,ignored_exceptions=(StaleElementReferenceException,))
    el=lambda css:d.find_element(By.CSS_SELECTOR,css)
    def click(css):
        # Bring the control clear of the sticky header and bottom bar, as a person would.
        d.execute_script("arguments[0].scrollIntoView({block:'center'})",el(css))
        el(css).click()
    def until(css, phrase):
        wait.until(lambda _: phrase in el(css).text)
    def status(expected):
        wait.until(lambda _:el("#position").get_attribute("data-status")==expected)
    def move(css):
        old=el("#position").get_attribute("data-version")
        click(css)
        wait.until(lambda _:el("#position").get_attribute("data-version")!=old)
    out=Path(".qa")
    out.mkdir(exist_ok=True)
    try:
        d.get(url)
        until(".score-line","97/2")
        print("desktop CSS viewport",d.execute_script("return [window.innerWidth,window.innerHeight]"))
        d.save_screenshot(str(out/"desktop.png"))
        click("[data-about]")
        assert el("dialog").is_displayed()
        el("dialog button").send_keys(Keys.ESCAPE)
        assert not el("dialog").is_displayed()
        move("[data-action=demo-start]")
        click("[data-catch]")
        until("#answer-box","Based on")
        assert len(el("#answer-box p").text.split()) in range(40,56)
        click("#voices summary")
        assert "Kabir" in el("#voices").text and "Isha" in el("#voices").text
        click("[data-guide=next]")
        status("rain")
        until(".rain","Rain stops play")
        click("[data-guide=next]")
        status("inspection")
        assert "169" in el(".rain").text and "141" not in el(".rain").text and not d.find_elements(By.CSS_SELECTOR,".equation")
        move("[data-mode=new]")
        assert "We do not know" in el(".rain").text
        click("[data-guide=next]")
        status("revised")
        assert "42" in el(".equation").text and "24" in el(".equation").text
        click(".open-question button")
        until("#answer-box","141")
        click("#answer-box [data-claim]")
        assert "ICC" in el("#answer-box details").text
        d.save_screenshot(str(out/"announcement.png"))
        click("#answer-box [data-inspect]")
        until("#tour-status","Return to match")
        click("[data-guide=next]")
        until("#tour-status","3 of 4")
        msg="How many balls are left in my separate room?"
        el("#react-form input").send_keys(msg,Keys.ENTER)
        until(".open-question",msg)
        click(".open-question button")
        until("#answer-box","24 balls")
        second=browser()
        try:
            second.get(url)
            assert "97/2" in second.find_element(By.CSS_SELECTOR,".score-line").text
            assert msg not in second.page_source
        finally:
            second.quit()
        click("[data-guide=next]")
        status("result")
        click("[data-guide=next]")
        assert len(d.find_elements(By.CSS_SELECTOR,"#story article"))==3
        assert "two" in el("#story").text.lower() or "new batter" in el("#story").text
        click("#story [data-seek]")
        status("revised")
        assert not d.find_elements(By.CSS_SELECTOR,"#story")
        d.refresh()
        status("revised")
        until(".open-question",msg)
        # Delay the delivery of an already-completed later-position HTTP response in the browser.
        move("[data-action=latest]")
        d.execute_script("""
          const original = window.fetch;
          window.testReleased=false;
          window.fetch=async (...args)=>{
            const answer=await original(...args);
            if(args[0]==='/answer'){
              window.testReceived=true;
              while(!window.testReleased) await new Promise(r=>setTimeout(r,25));
            }
            return answer;
          };
        """)
        click("[data-catch]")
        wait.until(lambda _:d.execute_script("return window.testReceived === true"))
        move("[data-action=demo-start]")
        d.execute_script("window.testReleased=true")
        time.sleep(.25)
        assert "138/3" not in el("#room").text and not el("#answer-box").is_displayed()
        # Keyboard, playback, refresh, mobile opening viewport and horizontal overflow.
        play=el("[data-play]")
        play.send_keys(Keys.ENTER)
        wait.until(lambda _:el("[data-play]").get_attribute("aria-label")=="Pause replay")
        click("[data-play]")
        old=el("#position").get_attribute("data-pos")
        d.execute_script("document.activeElement.blur()")
        el("body").send_keys(Keys.ARROW_RIGHT)
        wait.until(lambda _:el("#position").get_attribute("data-pos")!=old)
        move("[data-action=demo-start]")
        click("[data-guide=end]")
        el("#ask-form input").send_keys("What is the stadium ticket price?",Keys.ENTER)
        until("#answer-box","enough evidence")
        for key in ("estuary","heath","orchard","quarry","lantern"):
            Select(el("#match-select")).select_by_value(key)
            wait.until(lambda _:el("#position").get_attribute("data-match")==key)
            el("#ask-form input").send_keys("What happened in the 10th over?",Keys.ENTER)
            until("#answer-box","Over 10")
            click("#answer-box summary")
            until("#answer-box","Innings 2")
        d.refresh()
        for width,height in [(390,844),(320,700)]:
            d.execute_cdp_cmd("Emulation.setDeviceMetricsOverride",{"width":width,"height":height,"deviceScaleFactor":1,"mobile":True})
            d.refresh()
            d.execute_script("window.scrollTo(0,0)")
            d.save_screenshot(str(out/f"mobile-{width}.png"))
            print("viewport",width,height,d.execute_script("return [window.innerWidth,window.innerHeight,document.querySelector('[data-catch]').getBoundingClientRect().bottom]"))
            assert d.execute_script("return document.documentElement.scrollWidth <= window.innerWidth")
            assert d.execute_script("return document.querySelector('[data-catch]').getBoundingClientRect().bottom <= window.innerHeight")
            click("[data-open-group]" if width==320 else "[data-pane-choice=group]")
            assert el(".group").is_displayed()
            click(".open-question button")
            until("#answer-box","50 balls")
            assert el(".comp").is_displayed() and not el(".group").is_displayed()
            click("#answer-box [data-dismiss]")
            el("#scrubber").send_keys(Keys.HOME)
            wait.until(lambda _:el("#position").get_attribute("data-pos")=="1")
            move("[data-action=demo-start]")
            click("[data-guide=end]")
        print("PASS desktop guided journey, source and return, question posting, browser isolation, refresh, story revisit, delayed response discard, keyboard, playback, honest abstention, 390px and 320px viewports.")
    finally:
        d.quit()


if __name__=="__main__":
    run()
