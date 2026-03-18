from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)
    page = browser.new_page()
    page.goto('https://www.myperfectresume.com/signin')
    page.wait_for_load_state('domcontentloaded')
    page.wait_for_timeout(3000)

    inputs = page.evaluate("""() => {
        return Array.from(document.querySelectorAll('input')).map(e => ({
            type: e.type, name: e.name, id: e.id, placeholder: e.placeholder
        }))
    }""")
    print('INPUTS:')
    for i in inputs:
        print(' ', i)

    buttons = page.evaluate("""() => {
        return Array.from(document.querySelectorAll('button')).map(e => ({
            type: e.type, text: e.innerText.trim(), id: e.id
        }))
    }""")
    print('BUTTONS:')
    for b in buttons:
        print(' ', b)

    browser.close()