import puppeteer, { Page, HTTPResponse, ConsoleMessage } from "puppeteer";
import type UserCredentials from "./users.ts";
import * as fs from "node:fs";

/**
 * Maximum number of retry attempts for user processing
 * Defines how many times the system will attempt to process a user
 * before giving up and logging the failure
 */
const MAX_RETRIES = 2;

/**
 * Controls whether the browser opens. False blocks the browser opening
 * **WARNING** use `await` for fn [^1745381905] otherwise ~ 50 windows will open
 */
const HEADLESS_BROWSER = true;

/**
 * CLI flags: pass --kpi to run only KPI reports, --weekly for only weekly.
 * If neither is passed both report types run (default behaviour).
 */
const FLAG_KPI_ONLY    = Deno.args.includes("--kpi");
const FLAG_WEEKLY_ONLY = Deno.args.includes("--weekly");

/**
 * Enum for different report types
 */
enum ReportType {
  /**
   * Run this every month on the 5th day
   */
  ALL_KPI_REPORTS = "All KPI Reports",
  /**
   * Run this every Monday (Inventory), Tuesday (Gap and Top Shelf),
   * Additional new data comes in on Friday but it's unused and can be scooped
   * up on Monday
   */
  //WEEKLY_ACTION_REPORTS = "Weekly Action Reports",
}

/**
 * This is the label for the HTML Form element containing the Org Login details.
 */
const USER_ORG_NAME_ID = "#P101_USER_ORG_NAME";

/**
 * This is the label for the HTML Form element containing the User Login details.
 */
const USER_NAME_ID = "#P101_USERNAME";

/**
 * This is the label for the HTML Form element containing the Password details.
 */
const PASSWORD_ID = "#P101_PASSWORD";

/**
 * This is the label for the HTML Form element containing the Login button.
 */
const LOGIN_BUTTON_ID = "#P101_LOGIN";

/**
 * This is the ID selector for the HTML dropdown element containing supplier group options.
 * Only for the "All KPI Reports" Page
 * It's used to select different supplier groups to access their specific download links.
 */
const KPI_REPORTS_SUPPLIER_GROUP_ID = "#P204_SUPPLIER_GROUP";

/**
 * This is the ID selector for the HTML dropdown element containing supplier group options
 * for the "Weekly Action Reports" page.
 * It's used to select different supplier groups to access their specific download links.
 */
const ACTION_REPORTS_SUPPLIER_GROUP_ID = "#P207_SUPPLIER_GROUP";

let BASE_DOWNLOAD_PATH: string;

fs.readFile("./config.json", "utf8", (err, data) => {
  if (err) {
    console.error("Error reading file:", err);
    return;
  }
  try {
    const jsonData = JSON.parse(data); // Parse the JSON data
    BASE_DOWNLOAD_PATH = jsonData.data_directories.raw;
    console.log("Download Directory:", BASE_DOWNLOAD_PATH); // Access and log the 'name' variable
  } catch (parseErr) {
    console.error("Error parsing JSON:", parseErr);
  }
});

////////////////////////////////////////////////////////////////////////////////
//    __ __    __               ____              __  _
//   / // /__ / /__  ___ ____  / __/_ _____  ____/ /_(_)__  ___  ___
//  / _  / -_) / _ \/ -_) __/ / _// // / _ \/ __/ __/ / _ \/ _ \(_-<
// /_//_/\__/_/ .__/\__/_/   /_/  \_,_/_//_/\__/\__/_/\___/_//_/___/
////////////////////////////////////////////////////////////////////////////////

interface SupplierOption {
  value: string;
  text: string | null;
}

const getSupplierOptions = async (
  page: Page,
  reportType: ReportType = ReportType.ALL_KPI_REPORTS,
): Promise<SupplierOption[]> => {
  // Select the appropriate GROUP_ID based on the report type
  let GROUP_ID: string;
  switch (reportType) {
    case ReportType.ALL_KPI_REPORTS:
      GROUP_ID = KPI_REPORTS_SUPPLIER_GROUP_ID;
      break;
    case ReportType.WEEKLY_ACTION_REPORTS:
      GROUP_ID = ACTION_REPORTS_SUPPLIER_GROUP_ID;
      break;
    default: // Default to KPI reports
      GROUP_ID = KPI_REPORTS_SUPPLIER_GROUP_ID;
      break;
  }

  // Wait for the supplier group dropdown to be available
  await page.waitForSelector(GROUP_ID);
  console.log("Found supplier group dropdown");

  return page.evaluate((GROUP_ID) => {
    const select = document.querySelector(GROUP_ID);
    if (!select) return [];

    const options = Array.from(select.querySelectorAll("option"));
    return options
      .filter((option) => option.value !== "") // Skip the "Select Supplier Group" option
      .map((option) => ({
        value: option.value,
        text: option.textContent,
      }));
  }, GROUP_ID);
};

interface DownloadLink {
  text: string;
  href: string;
  id: string;
  className: string;
  supplierGroup: null | string; // This will need to be populated later
}

const findDownloadLinks = async (page: Page): Promise<DownloadLink[]> => {
  return page.evaluate(() => {
    const links: HTMLAnchorElement[] = Array.from(
      document.querySelectorAll("a"),
    );
    return links
      .filter(
        (link: HTMLAnchorElement) =>
          link.href &&
          // Filter for links that appear to be downloads
          (link.href.includes("download") ||
            link.href.includes("export") ||
            link.href.includes(".xlsx") ||
            link.href.includes(".xls") ||
            link.href.includes(".zip") ||
            link.href.includes("get_blob_file") ||
            link.href.includes(".csv") ||
            link.href.includes(".pdf") ||
            link.textContent?.toLowerCase().includes("download") ||
            link.textContent?.toLowerCase().includes("export")),
      )
      .map(
        (link: HTMLAnchorElement): DownloadLink => ({
          text: link.textContent?.trim() || "",
          href: link.href,
          id: link.id || "",
          className: link.className || "",
          supplierGroup: null, // Will be populated later
        }),
      );
  });
};

// NOTE We could pass the browser and create a new page to download in
// but there's no need with this website as the link will trigger a download
// without navigating or redirecting
const downloadFile = async (
  downloadPage: Page,
  linkInfo: DownloadLink,
  download_path: string,
): Promise<void> => {
  console.log(`Processing download link: ${linkInfo.text}`);

  try {
    // Configure the page to handle downloads
    const cdpSession = await downloadPage.target().createCDPSession();
    const downloadPath = `${BASE_DOWNLOAD_PATH}/${download_path}`;
    await cdpSession.send("Page.setDownloadBehavior", {
      behavior: "allow",
      downloadPath: downloadPath,
    });

    // Set up specific error handling for navigation
    downloadPage.on("response", (response: HTTPResponse) => {
      const status = response.status();
      if (status >= 400) {
        console.error(
          `CRITICAL ERROR: Download failed with HTTP status ${status} for ${
            linkInfo.text
          } at ${response.url()}`,
        );
      }
    });

    // Ignore specific expected errors
    downloadPage.on("console", (msg: ConsoleMessage) => {
      if (
        msg.type() === "error" &&
        msg.text().includes("net::ERR_ABORTED") &&
        msg.text().includes("get_blob_file")
      ) {
        // This is expected behavior for successful downloads, ignore it
        return;
      }

      // Log other console errors as they might be important
      if (msg.type() === "error") {
        console.warn(
          `Browser console error during download of ${
            linkInfo.text
          }: ${msg.text()}`,
        );
      }
    });

    // Track if the download actually started
    let downloadStarted = false;
    downloadPage.on("download", (download) => {
      downloadStarted = true;
      console.log(
        `Download started for: ${linkInfo.text} (${linkInfo.supplierGroup})`,
      );
    });

    // Navigate to the download link
    await downloadPage.goto(linkInfo.href, { waitUntil: "networkidle0" });

    // Wait a bit longer for the download to complete
    await new Promise<void>((resolve) => setTimeout(resolve, 3000));

    // Verify download success
    if (!downloadStarted) {
      // Check if file exists in download directory
      const fs = require("fs");
      const path = require("path");
      const files = fs.readdirSync(BASE_DOWNLOAD_PATH);
      const recentFiles = files.filter((file: string) => {
        const filePath = path.join(BASE_DOWNLOAD_PATH, file);
        const stats = fs.statSync(filePath);
        // Check if file was created in the last 5 seconds
        return Date.now() - stats.birthtimeMs < 5000;
      });

      if (recentFiles.length === 0) {
        console.error(
          `CRITICAL ERROR: No download detected for ${linkInfo.text}. This is a mission critical failure.`,
        );
      } else {
        console.log(
          `Download confirmed for ${linkInfo.text} (${
            linkInfo.supplierGroup
          }): ${recentFiles.join(", ")}`,
        );
      }
    }

    // Close the download page and CDP session
    await downloadPage.close();
    await cdpSession.detach();

    // Wait a moment between downloads
    await new Promise<void>((resolve) => setTimeout(resolve, 1000));
  } catch (error: any) {
    // Handle unexpected errors

    if (!error.message.includes("net::ERR_ABORTED")) {
      console.error(
        `CRITICAL ERROR: Unexpected failure downloading ${linkInfo.text} (${linkInfo.supplierGroup}): ${error.message}`,
      );
    }
  }
};

const selectSupplierGroup = async (
  page: Page,
  option: SupplierOption,
  reportType: ReportType = ReportType.ALL_KPI_REPORTS,
): Promise<SupplierOption> => {
  console.log(
    `Selecting supplier group: ${option.text} (value: ${option.value})`,
  );

  // This is the ID selector for the HTML dropdown element containing supplier group options.
  const KPI_REPORTS_SUPPLIER_GROUP_ID = "#P204_SUPPLIER_GROUP";
  const ACTION_REPORTS_SUPPLIER_GROUP_ID = "#P207_SUPPLIER_GROUP";

  // Select the appropriate GROUP_ID based on the report type
  const GROUP_ID =
    reportType === ReportType.ALL_KPI_REPORTS
      ? KPI_REPORTS_SUPPLIER_GROUP_ID
      : ACTION_REPORTS_SUPPLIER_GROUP_ID;

  // Select the option
  await page.select(GROUP_ID, option.value);

  // Wait for the page to load after selection (the form submits automatically due to onchange)
  await page.waitForNavigation({ waitUntil: "networkidle0" });

  console.log(`Loaded data for supplier group: ${option.text}`);

  return option;
};

////////////////////////////////////////////////////////////////////////////////
//    __  ___     _
//   /  |/  /__ _(_)__
//  / /|_/ / _ `/ / _ \
// /_/  /_/\_,_/_/_//_/
////////////////////////////////////////////////////////////////////////////////

// Login to the page ///////////////////////////////////////////////////////////
/**
 * Fills in the Login Form fields at the bunnings connect login page.
 * Clicks the login button and waits for the page to navigate
 */
const login = async (
  page: Page,
  user_credentials: UserCredentials,
): Promise<void> => {
  const selectors = [
    { selector: USER_ORG_NAME_ID, value: user_credentials.org },
    { selector: USER_NAME_ID, value: user_credentials.user },
    { selector: PASSWORD_ID, value: user_credentials.password },
  ];

  for (const { selector, value } of selectors) {
    await page.waitForSelector(selector);
    await page.locator(selector).fill(value);
  }

  // Click the login button and wait for navigation
  await Promise.all([page.waitForNavigation(), page.click(LOGIN_BUTTON_ID)]);
};

interface Link {
  text: string;
  href: string;
}

const get_all_links = async (page: Page): Promise<Link[]> => {
  return await page.evaluate(() => {
    const anchors: HTMLAnchorElement[] = Array.from(
      document.querySelectorAll("a"),
    );
    return anchors.map((anchor: HTMLAnchorElement): Link => {
      return {
        text: anchor.textContent?.trim() || "", // Default to an empty string if textContent is null
        href: anchor.href,
      };
    });
  });
};

async function collect_download_links(
  page: Page,
  reportType: ReportType = ReportType.ALL_KPI_REPORTS,
): Promise<DownloadLink[]> {
  const allDownloadLinks: DownloadLink[] = [];

  // Find all Download Links
  const downloadLinks = await findDownloadLinks(page);
  console.log(
    `Found ${downloadLinks.length} download links for Base Level supplier group`,
  );

  // These have no supplier group, so we use root to denote them
  // Some suppliers have a supplier group drowdown
  downloadLinks.forEach((link) => {
    link.supplierGroup = "root";
    allDownloadLinks.push(link);
  });

  // Loop through the Dropdown //////////////////////////////////////////////////
  // Move through the Supplier Group Dropdown and Find all Download Links
  // The dropdown looks like this
  /*
   * ```html
   * <select id="P204_SUPPLIER_GROUP" name="P204_SUPPLIER_GROUP" class="selectlist apex-item-select" size="1" onchange="apex.submit('P204_SUPPLIER_GROUP');"><option value="" selected="selected">- Select Supplier Group -</option>
   * <option value="100004172">AUSTPANPROD_AU_GRP</option>
   * <option value="1885">BOR116</option>
   * <option value="100004212">BOR117</option>
   * <option value="100004211">BOR118</option>
   * <option value="100004210">BOR119</option>
   * <option value="100004209">BOR120</option>
   * </select>
   * ```
   */

  // Get all the option values from the dropdown
  const supplierOptions = await getSupplierOptions(page, reportType);
  console.log(`Found ${supplierOptions.length} supplier options`);

  // Wait a second before proceeding to try all the options
  await new Promise<void>((resolve) => setTimeout(resolve, 1000));

  // First pass: collect all download links for each supplier group
  for (const option of supplierOptions) {
    let retryCount = 0;
    let success = false;

    while (!success && retryCount < MAX_RETRIES) {
      try {
        // Select the supplier group and wait for page to load
        await selectSupplierGroup(page, option, reportType);

        // Find all download links on the current page
        const downloadLinks = await findDownloadLinks(page);
        console.log(
          `Found ${downloadLinks.length} download links for supplier group: ${option.text}`,
        );

        // Add supplier group info to each link
        downloadLinks.forEach((link) => {
          link.supplierGroup = option.text;
          allDownloadLinks.push(link);
        });

        success = true;
      } catch (error) {
        retryCount++;
        console.error(
          `Error processing supplier group ${option.text} (attempt ${retryCount}/${MAX_RETRIES}): ${error}`,
        );

        if (retryCount >= MAX_RETRIES) {
          console.error(
            `Failed to process supplier group ${option.text} after ${MAX_RETRIES} attempts`,
          );
        } else {
          console.log(`Retrying supplier group ${option.text} in 2 seconds...`);
          await new Promise<void>((resolve) => setTimeout(resolve, 2000));
        }
      }
    }

    // Wait a second before proceeding to the next option
    await new Promise<void>((resolve) => setTimeout(resolve, 1000));
  }

  return allDownloadLinks;
}

/**
 * Navigates to a specific link on the page by finding a link containing the provided text.
 * First opens the "Business" dropdown menu to ensure all links are populated in the DOM,
 * then searches for and navigates to the specified link.
 *
 * @param page - The Puppeteer Page object representing the current browser page
 * @param reportType - The report type to navigate to (from ReportType enum)
 */
async function navigate_to_link_with_text(page: Page, reportType: ReportType) {
  await open_dropdown_menu(page);
  console.log("Navigating to Link with Text ", '"', reportType, '"');

  // Get all hyperlinks on the page
  console.log("Get all Hyperlinks...");
  const links = await get_all_links(page);

  // Print all links
  console.log("Found ", links.length, " links in page");
  // Find and click the report link
  console.log("Looking for ,", '"', reportType, '"', " link...");
  const reportLink = links.find((link) => link.text.includes(reportType));

  if (reportLink) {
    console.log("Found ", '"', reportType, '" link:', reportLink.href);
    await page.goto(reportLink.href);
    console.log(`Navigated to ${reportType} page`);
  } else {
    console.log(`Could not find "${reportType}" link`);
  }
}

/**
 * Opens the *Business* drop down menu from the bunnings connect website.
 * The DOM is not populated with links like "All KPI Reports" and
 * "Weekly Action Reports* until this is clicked.
 */
async function open_dropdown_menu(page: Page) {
  // This is needed to populate the DOM with the link to the KPI Reports
  await page.waitForSelector(".a-Menu-subMenuCol .icon-menu-split-drop-down");
  await page.locator(".a-Menu-subMenuCol .icon-menu-split-drop-down").click();

  // This doesn't work, may require some debugging
  // await navigate_to_link_with_text(page, "Business");
}

/**
 * Creates a sanitized directory path from user name and organization.
 * Removes special characters and spaces to create a safe directory name.
 */
const buildUserDirectoryPath = (
  user: UserCredentials,
  report_type: ReportType,
): string => {
  // Combine name and org to create a unique identifier
  let dirName = `${user.name}_${user.org}`;

  let report_dir: string;
  switch (report_type) {
    case ReportType.ALL_KPI_REPORTS:
      report_dir = "kpi_reports";
      break;
    case ReportType.WEEKLY_ACTION_REPORTS:
      report_dir = "action_reports";
      break;
  }

  // Replace any characters that would be problematic in a directory path
  // Replace spaces, special chars with underscores, remove any other unsafe chars
  dirName = dirName
    .replace(/[^a-zA-Z0-9_]/g, "_") // Replace special chars with underscore
    .replace(/_{2,}/g, "_") // Replace multiple underscores with single
    .replace(/^_|_$/g, ""); // Remove leading/trailing underscores

  // Make the directory
  // Get current date information
  const now = new Date();
  const year = now.getFullYear();
  const month = getMonthString(now);

  // Format as YYYY/MM-MonthName/dirName/report_dir
  return `${year}/${month}/${dirName}/${report_dir}`;
  return `${dirName}/${report_dir}`;
};

/**
 * Formats a Date object into a string representation of month in format "MM-MonthName"
 * @param now - Date object to extract month information from
 * @returns Formatted month string (e.g. "01-January")
 */
function getMonthString(now: Date): string {
  const month = now.getMonth() + 1; // JavaScript months are 0-indexed
  const monthNames = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
  ];
  const monthName = monthNames[now.getMonth()];

  // Format as YYYY/MM-MonthName/dirName/report_dir
  return `${month.toString().padStart(2, "0")}-${monthName}`;
}

// Main function to run everything
async function main(
  user: UserCredentials,
  reportType: ReportType = ReportType.ALL_KPI_REPORTS,
): Promise<void> {
  // Start the Browser ///////////////////////////////////////////////////////////
  const browser = await puppeteer.launch({
    headless: HEADLESS_BROWSER,
    devtools: HEADLESS_BROWSER,
  });
  const page = await browser.newPage();
  await page.setViewport({ width: 1080, height: 1024 });
  const url = "https://connect.bunnings.com.au/";
  await page.goto(url);

  await login(page, user);

  // Use Object.values to automatically get all report types from the enum.
  // Filter to a single type when --kpi or --weekly is passed on the CLI.
  for (const report_type of Object.values(ReportType)) {
    if (FLAG_KPI_ONLY    && report_type !== ReportType.ALL_KPI_REPORTS)       continue;
    if (FLAG_WEEKLY_ONLY && report_type !== ReportType.WEEKLY_ACTION_REPORTS) continue;
    await navigate_to_link_with_text(page, report_type);
    const download_path = buildUserDirectoryPath(user, report_type);
    await download_page_content(page, report_type, download_path);
  }

  // Keep the browser open for inspection
  // To close it, uncomment the following line
  await browser.close();
}

/**
 * Downloads all available content from the current page.
 *
 * This function collects all download links from the current page,
 * including those from any supplier group dropdowns, and then
 * processes each download sequentially.
 *
 * @param page - The Puppeteer Page object representing the current browser page
 * @returns A Promise that resolves when all downloads are complete
 */
async function download_page_content(
  page: Page,
  reportType: ReportType = ReportType.ALL_KPI_REPORTS,
  download_path: string,
) {
  // Create an array to store all download links with their associated supplier groups
  const allDownloadLinks: DownloadLink[] = [];

  const download_links_on_page = await collect_download_links(page, reportType);

  download_links_on_page.forEach((link) => {
    link.supplierGroup = "root";
    allDownloadLinks.push(link);
  });

  console.log(`Total download links collected: ${allDownloadLinks.length}`);

  // Download Everything ////////////////////////////////////////////////////////
  // Second pass: download all collected links
  for (const link of allDownloadLinks) {
    await downloadFile(page, link, download_path);
  }
}

// Import users and run main function for each one
import users from "./users.ts";

/**
 * Process a single user with retry logic for downloading
 * @param user - User credentials for login
 * @param maxAttempts - Maximum number of retry attempts
 * @returns Promise that resolves when processing is complete
 */
async function processUserWithRetry(
  user: UserCredentials,
  maxAttempts: number = MAX_RETRIES,
): Promise<void> {
  let attempts = 0;
  let success = false;

  while (!success && attempts < maxAttempts) {
    attempts++;
    try {
      await main(user);
      success = true;
    } catch (error: unknown) {
      console.error(
        `[LOGIN ERROR] Attempt ${attempts}/${maxAttempts} failed for ${user.name}: `,
        error,
      );

      if (attempts >= maxAttempts) {
        console.error(
          `[LOGIN ERROR] All ${maxAttempts} attempts failed for ${user.name}. Giving up.`,
        );
        logFailedDownload(user, error);
      } else {
        console.log(`Retrying in 3 seconds...`);
        await new Promise((resolve) => setTimeout(resolve, 3000));
      }
    }
  }
}

/**
 * Log failed download attempt details to a file:
 *
 * @param user - User credentials that failed
 * @param error - The error that occurred
 */
function logFailedDownload(user: UserCredentials, error: unknown): void {
  // Import fs as ESM instead of using require
  const logDir = "./error_logs";

  // Create logs directory if it doesn't exist
  if (!fs.existsSync(logDir)) {
    fs.mkdirSync(logDir, { recursive: true });
  }

  const timestamp = new Date().toISOString().replace(/:/g, "-");
  const logFile = `${logDir}/failed_download_${user.name}_${timestamp}.json`;

  const failureDetails = {
    user: user.name,
    org: user.org,
    timestamp: new Date().toISOString(),
    error: error instanceof Error ? error.toString() : String(error),
    stack: error instanceof Error ? error.stack : "No stack trace available",
  };

  fs.writeFileSync(logFile, JSON.stringify(failureDetails, null, 2));
  console.log(`Failure details saved to ${logFile}`);
}

// Process each user - must be awaited to prevent too many browser windows
for (const user of users) {
  // NOTE if running interactive, use await here, you'll have far too many windows
  // fn [^1745381905]
  await processUserWithRetry(user);
}

/* [^1745381905]
 * Actually, it seems that we need to await otherwise we hit errors
 * Also, it uses 10 GB RAM which could trigger OOM (not fun)

*/
