# Put JalRakshak on GitHub Pages

With one free GitHub account you can publish the dashboard, use a free github.io address and schedule data checks while your laptop is off. This package is for a public project. The site serves dated snapshots. Your browser generates PDFs and downloads the CSV files.

**No payment details are needed for the standard free setup.** Keep your account on GitHub Free. This uses a public repository and standard Linux runners. If asked for a payment method or paid runner, stop. Do not choose a trial. Anyone can see the files you publish, including your source code. Upload only the clean project files you have permission to share.

## 1. Create a free account

Open [GitHub signup](https://github.com/signup) and verify your email. Install [GitHub Desktop](https://desktop.github.com/download/) on Windows and sign in to the same account. You will not need a server, card, SSH key, API token, purchased domain or local Python installation to publish.

## 2. Create a new repository

In GitHub Desktop choose **File → New repository**. Name it **jalrakshak**. Use a new empty location away from Downloads. Select **Initialize this repository with a README**. Leave Git ignore and License at None. Create the repository. Check that the current branch is **main**. If necessary, use Branch → Rename to change it to main before publishing.

Click **Publish repository**. Confirm the correct personal account. Clear **Keep this code private** so the repository is public and choose **Publish repository**. This first step publishes only the initial README. Do this only if you accept that the project will be public.

## 3. Enable Pages

In GitHub Desktop use **Repository → View on GitHub**. Select **Settings → Pages** in the browser. Under **Build and deployment**, set **Source** to **GitHub Actions**. You do not need to configure a suggested template. This package includes its own workflow. Check that Actions are enabled for the repository.

## 4. Copy the project into the repository

1. In Windows Explorer right-click **JalRakshak-GitHub.zip → Extract All**. Open the extracted **JalRakshak** folder.
2. You should see **publish.py**, **web**, **observatory**, **publication** and **.github** together. Turn on **View → Show → Hidden items** if needed. The file .github/workflows/pages.yml must be present.
3. In GitHub Desktop select **Repository → Show in Explorer**. This opens the repository you created in step 2.
4. Copy the **contents** of the extracted JalRakshak folder into that repository. Replace the starter README you just created if prompted. At the top level, publish.py should be alongside .github. Do not copy the ZIP or put the project inside a second folder.
5. Keep the repository free of private documents, .env, keys and local caches. Use the supplied .gitignore. This release has no personal credentials.

## 5. Publish the code

In GitHub Desktop open **Changes**. Review the files. Confirm that .github/workflows/pages.yml appears. In **Summary** enter **Publish JalRakshak**. Choose **Commit to main** and **Push origin**. The first push triggers a build. There is no need to run Start.bat for this.

## 6. Open the website

Go back to the repository in the browser. Choose **Actions → Update and publish JalRakshak** and open the newest run. Provider downloads and validation may take several minutes. When the deploy job succeeds, visit **Settings → Pages → Visit site**. Your usual URL is **https://YOUR-USERNAME.github.io/jalrakshak/**. Use the URL GitHub actually displays and include the project path.

Open the website on a phone. Search **Mettur**, zoom a map, then open **Dams**, filter by Rajasthan and try the PDF. The Rajasthan filter should contain 316 entries over 27 pages. Open **Update status** in the footer and check the build date, attempts and successful responses.

## 7. Keep updates running

Your laptop can now be off. An hourly job is scheduled for minute 23 UTC. Opening a profile or selecting **Reload snapshot** reads the latest publication. It does not start a new government or satellite request.

- **Shared reports** are checked every 2–12 hours when due. Each build queues up to 32 of 680 linked station identifiers, up to two large grouped archives and up to four of the 22 saved satellite locations. It checks the news feeds on an hourly schedule. Network failures, quotas and provider rate limits can delay data.
- **Data coverage** varies. The site lists 6,814 dams. It only shows measurements matched to their source. Satellite data describes water visible at selected sites. The hosted site provides maps for other locations without on-demand imagery. Always read the observation date and source.
- **Scheduling can pause.** GitHub can delay or drop scheduled runs, and disables a public repository's schedule after 60 days without repository activity. Check Actions regularly. If disabled, select **Actions → Update and publish JalRakshak → Enable workflow**. To publish now choose **Run workflow → main → Run workflow**.
- **Published data** stays available between builds while GitHub Pages is active. A failed build usually leaves the last successful version in place. The orange date indicator alerts you to late or partial snapshots. The app cannot guarantee uninterrupted uptime, instrument accuracy or live flood warnings.

## If setup fails

- No workflow listed usually means the .github directory is missing, nested inside another directory or has not been pushed. Open the main branch on GitHub and verify .github/workflows/pages.yml.
- If the run is skipped, check that the repository is public, the branch is main and Actions are enabled. This workflow deliberately skips private projects.
- A Pages error during deployment usually means the publishing source is not GitHub Actions, the repository settings restrict Actions or Pages is not enabled. Correct the setting and rerun the workflow.
- A missing report does not necessarily indicate a deployment error. Inspect the source table under **Sources & ranking**. The packaged snapshot contains 260 register dams with at least one saved measurement. Newly retrieved values can change this count.
- You can stop the scheduled jobs under Actions by disabling the workflow. Unpublish under Settings → Pages if you no longer want the website online. Public repository files are separate and remain public.

## Free plan and privacy

Use GitHub Free with a personal public repository for this non-commercial project. The build uses GitHub's built-in workflow token. It never asks you for a personal access token. Only the dist folder goes to the website. The repository itself is public, including the source and supporting files. Check data licences and attributions before publication. The scheduler uses disposable GitHub Actions cache storage for public observations. It can be evicted. The workflow removes its own temporary deployment archive after a successful deployment to reduce storage use. It never deletes your repository or the published site.

GitHub Pages has usage limits, including a soft bandwidth limit of 100 GB per month. Without a payment method, usage may be blocked at a limit. There is no guaranteed service level. Workflows can require account verification. If a payment method is requested, leave it blank and do not upgrade.

## Official documentation

- [GitHub Pages setup](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)
- [Creating a repository in GitHub Desktop](https://docs.github.com/en/desktop/overview/creating-your-first-repository-using-github-desktop)
- [GitHub Actions free usage](https://docs.github.com/en/billing/concepts/product-billing/github-actions)
- [Scheduled workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)
- [GitHub Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits)
