# Bunnings Connect Downloader

## Overview

This project automatically downloads Bunnings Connect data. It is driven by `main.py` which calls `deno` to run `file.ts` which uses puppeteer to download the files.

The [docs/main.org](./docs/main.org) provides a greater overview.

## Notes

1. Downloading the KPI Reports can take a long time, if only the action reports are required, comment out `ALL_KPI_REPORTS` from the `enum ReportType` and run the script with `python main.py etl`

## Usage
### ETL
1. Clone this Repo
    ```sh
    git clone https://github.com/GforceAus/bunnings_connect_puppeteer
    cd bunnings_connect_puppeteer
    npm install
    npx puppeteer browsers install chrome
    ```

2. Install the deps
    ```
    # just deps
    sudo pacman -S alsa-lib pango libxrandr libxrandr libxdamage libxcomposite libxkbcommon tealdeer pkgfile cups atk nss just deno uv earlyoom
    npm install
    npx puppeteer browsers install chrome
    ```
3. Run it
    ```sh
    # Run `earlyoom` if it's not already running in the background
    just etl
    # Or watch
    just watch
    ```
4. Review Errors

    > [!NOTE]
    > The `./error_logs` will be cleared each time this script runs

    Errors will be placed in `./error_logs` as `.json` files, these need to be cleared

    1. Attempt to log in to the clients page
        - If the password was wrong, that's the issue, comment it out from `./users.ts` using `//` and report the incorrect credentials to the *Client Relations* team.
    2. Verify that the content can be downloaded manually
        - If there's a popup for contract acceptance -- this was the issue
        - If it the data can be downloaded but the script doesn't work, report this issue to the Data Team or email *Rgreenup at Gforceaus dot com*
        - This can be automated to a degree, with the following changes, pages that don't finish should stay open, allowing the user to run the script and then clear faulty pages:
            1. move the `await browser.close()` in `file.ts`  from the `finally` block into the `try` block
            2. Disable headless in `file.ts` (see below for a `diff`)

    3. Re-run the script
        - Either comment out the non-errored users, OR
        - Just re-run the whole thing
### Upload Individual CSV Files

1. Open `main.py`
2. Comment out the call to the `extract()`  function in `def etl()`
2. Comment out the call to the `archive()` function in `def_etl()`
    - Failure to do this will lead to the s3 bucket being clobbered by out of date data.
2. Clear the `data` and `error_logs` directory with `rm -r data error_logs`
3. Place the csv files under `./data/raw`
4. Run the script with `uv run -- python main.py etl
5. Reset the application with `git reset --hard`

## Troubleshooting

### Out of Memory

1. Disable headless in `file.ts`

    ```sh
    1c1
    < const HEADLESS_BROWSER = true;
    ---
    > const HEADLESS_BROWSER = false;
    ```

2. Resolve Error Messages in logs for `bunnings_connect_puppeteer/error_logs`

    I'm pretty sure this happens because of things like popups in the Bunnings Connect page. I think it's simplest to clear those error_logs and try re-running again to work through them all.

    In the future we'll optimize this, it's just not clear why it's ocurring right now.

