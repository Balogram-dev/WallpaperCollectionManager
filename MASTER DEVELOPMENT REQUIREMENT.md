# MASTER DEVELOPMENT REQUIREMENT
# Wallpaper Collection Manager: Cloud Library, Windows Distribution and Synchronization

## 1. Project Objective

I want to evolve Wallpaper Collection Manager into a properly distributable Windows desktop application with a centrally hosted online wallpaper collection.

The goal is simple:

A new user should be able to visit our GitHub repository, download the Windows installer, install the application, launch it, and download the complete official wallpaper collection directly to their computer.

Users must not need to manually copy wallpaper folders, database files, thumbnails, or other project files from another computer.

The application should manage both the online wallpaper collection and each user's local library.

The application must remain fully functional offline after the wallpapers have been downloaded.

## 2. Confirmed Architecture and Services

Use the following architecture:

| Technology / Service | Responsibility |
|---|---|
| Tauri 2 | Windows desktop application shell |
| React | Application interface |
| TypeScript | Frontend application logic |
| Vite | Frontend development and build |
| Tailwind CSS | Interface styling |
| Python | Image processing and analysis |
| Pillow | Image manipulation and conversion |
| OpenCV | Advanced image analysis |
| SQLite | Local application database |
| Cloudinary | Online wallpaper storage and image delivery |
| GitHub Releases | Windows installer and application distribution |
| Tauri Updater | Secure application updates |
| Local filesystem | Actual wallpaper files, thumbnails, previews and derivatives |

### Important architectural decisions

1. Cloudinary is the central online storage and delivery service.
2. The complete approved wallpaper collection must be downloaded during first-launch setup by default.
3. GitHub Releases hosts the installer, release notes, and application update assets.
4. SQLite remains the local operational database.
5. Actual image files must be stored on the user's computer, not inside SQLite.
6. The online wallpaper catalog will use versioned JSON manifests hosted through Cloudinary.
7. Do not introduce Supabase, Firebase, MongoDB, PostgreSQL, or another cloud database for the initial implementation.
8. Do not introduce a separate backend API unless the audit identifies a genuine requirement that cannot be handled securely and reliably with the selected architecture.

Cloudinary is the asset storage and delivery service. It is not a replacement for the local filesystem or SQLite.

## 3. Phase 0: Audit and Prepare the Existing Collection

Before writing code, uploading images, or changing the existing architecture, conduct a complete audit.

The developer's latest report states that the worker detected 1,007 library items. The original completed library baseline contained 846 wallpapers. Reconcile these numbers before proceeding.

Inspect:

- All original wallpaper images.
- Converted landscape wallpapers.
- Generated thumbnails.
- Preview images.
- Contact sheets.
- Catalog files.
- Existing SQLite database and schema.
- Existing metadata and source information.
- Existing image-processing scripts.
- Existing download and import functionality.
- Existing application settings and library paths.

Establish:

1. Actual number of original wallpapers.
2. Actual number of converted derivatives.
3. Actual number of thumbnails and previews.
4. Total number of unique wallpaper assets.
5. Total storage size in bytes and GB.
6. Actual file formats and dimensions.
7. Missing, corrupt, duplicate, or unreferenced files.
8. Existing source URLs and metadata completeness.
9. Existing database and catalog consistency.
10. Which wallpapers have confirmed redistribution rights.

### Licensing and redistribution review

The collection includes images obtained from Pinterest and other third-party sources.

Having downloaded an image does not automatically grant permission to redistribute it to every application user.

Classify assets into:

- Approved for public redistribution.
- Approved with specific attribution or licence conditions.
- Available for linking or discovery only.
- Licence unknown or not verified.
- Not approved for redistribution.

Only approved assets should enter the public downloadable collection.

Do not upload or distribute unverified third-party images as though they are owned by the project.

### Phase 0 deliverables

Produce:

- Complete library inventory.
- Actual storage calculation.
- Licensing and redistribution report.
- Missing and duplicate asset report.
- Current database and catalog assessment.
- Cloudinary storage and bandwidth estimate.
- Proposed upload structure.
- Final implementation plan.
- Expected recurring service costs.

Stop and report the findings before beginning the upload or making destructive changes.

## 4. Phase 1: Cloudinary Integration and Storage Structure

Use Cloudinary as the central online home for the approved wallpaper collection.

Create a dedicated Cloudinary environment for Wallpaper Collection Manager.

Organize the assets into logical groups, for example:

- `wallpapers/originals/`
- `wallpapers/converted/`
- `wallpapers/thumbnails/`
- `wallpapers/previews/`
- `wallpapers/catalog/`

### Storage requirements

- Upload all approved original wallpapers.
- Upload approved converted landscape versions.
- Upload or generate the necessary thumbnails.
- Upload or generate preview assets.
- Preserve original filenames, formats, dimensions, and quality.
- Maintain stable wallpaper IDs.
- Use predictable Cloudinary public IDs.
- Keep original and converted versions distinguishable.
- Preserve available source URLs, titles, categories, tags, and licensing information.
- Store Cloudinary delivery locations in the online catalog.
- Avoid uploading duplicate assets unnecessarily.

Do not reduce the quality of original wallpapers when uploading them.

Thumbnails and previews may use optimized versions, but the original files must remain available for full-quality downloads.

### Upload management

Create a separate administrative upload workflow.

It should support:

- Uploading approved wallpapers.
- Uploading thumbnails and previews.
- Adding new wallpaper records.
- Updating existing asset metadata.
- Publishing new catalog versions.
- Checking failed uploads.
- Verifying uploaded files.
- Producing upload reports.

Do not expose Cloudinary API secrets inside the desktop application.

All privileged upload, update, and deletion operations must use a secure administrative process.

Store credentials securely using environment variables or an appropriate secure configuration. Never commit secrets to GitHub.

The ordinary desktop application should only need public read access to approved assets and manifests.

## 5. Phase 2: Online Wallpaper Catalog and Version Management

Create a structured, versioned JSON manifest for the official wallpaper collection.

The manifest is the central source of information used by the desktop application to understand which wallpapers exist online and which files are available for download.

### Each wallpaper record must contain

- Stable wallpaper ID.
- Filename.
- Cloudinary public ID.
- Original image delivery URL.
- Thumbnail delivery URL.
- Preview delivery URL.
- Actual width and height.
- Resolution classification.
- Orientation.
- Aspect ratio.
- Image format.
- File size.
- Category.
- Tags.
- Original or converted status.
- Parent wallpaper ID for derivatives where applicable.
- Source URL where available.
- Licensing and redistribution information.
- File checksum.

### Catalog versioning

Support versioned catalog manifests, for example:

- `catalog-v1.json`
- `catalog-v2.json`
- `latest.json`

The application must be able to retrieve the latest catalog and determine which version it is using.

Use Cloudinary to host and deliver the JSON catalog.

The manifest should be publicly readable but must not contain private credentials or sensitive information.

### Catalog synchronization

The application should compare the latest online manifest with the local database and identify:

- New wallpapers.
- Modified wallpapers.
- Missing local files.
- Unchanged wallpapers.
- Removed online records.

Do not download the entire collection again when only a few assets have changed.

Do not automatically delete local files when an online record disappears.

Preserve stable IDs so that existing favorites, collections, editing history, and user references remain valid.

## 6. Phase 3: First-Launch Library Setup

This is one of the most important requirements.

When a user installs and launches the application for the first time, the application must guide them through setting up their local wallpaper library.

### Step 1: Detect existing library

Check whether a valid local Wallpaper Collection Manager library already exists.

If a library exists:

- Connect to the existing library.
- Validate its database and file paths.
- Avoid duplicating its images.
- Preserve existing records, favorites, collections, and edits.
- Offer synchronization with the latest online catalog.

If no library exists, proceed to first-launch setup.

### Step 2: Welcome screen

Display a clean setup screen explaining that the official wallpaper collection will be downloaded to the computer.

Explain that the user will be able to browse and edit downloaded wallpapers offline.

### Step 3: Choose library location

Allow users to select where the wallpaper collection will be stored.

Do not force every user to use a hardcoded Documents directory.

Remember the selected location for future application launches.

Validate that the selected directory is writable and has sufficient space.

### Step 4: Check download requirements

Before downloading, display:

- Total approved wallpaper count.
- Total download size.
- Available disk space.
- Required disk space, including temporary download and processing space.
- Internet connection status.
- Estimated download time when reasonably calculable.

Prevent the download from starting when there is insufficient storage.

### Step 5: Download the complete collection

The default first-launch behaviour must be to download the complete approved wallpaper collection.

Download:

- Original landscape wallpapers.
- Original portrait wallpapers.
- Approved converted landscape wallpapers.
- Any other approved device-specific wallpapers.

The user should not need to select each wallpaper individually.

### Step 6: Download manager

Display:

- Overall download progress.
- Current wallpaper being downloaded.
- Total files.
- Completed files.
- Remaining files.
- Failed files.
- Download speed.
- Estimated remaining time when available.

Support:

- Pause.
- Resume.
- Cancel.
- Retry failed downloads.
- Controlled concurrent downloads.
- Network interruption recovery.
- Temporary file handling.
- Checksum verification.

If the application closes or Windows shuts down during downloading, it should safely recover and continue from the last completed files.

Do not restart the entire download unnecessarily.

### Step 7: Build the local library

After downloading:

- Verify downloaded files.
- Populate or update SQLite.
- Register wallpaper metadata.
- Connect original and converted versions.
- Generate missing thumbnails where appropriate.
- Generate or download necessary previews.
- Register categories and tags.
- Validate all file paths.
- Run library integrity checks.

### Step 8: Setup completion

Display a completion summary containing:

- Total wallpapers downloaded.
- Total files verified.
- Total storage used.
- Failed or skipped items.
- Any remaining issues.

The user can then enter the main application.

### Optional online browsing

Although the default setup must download the complete collection, allow users to browse online previews and download the full collection later if they explicitly choose that alternative.

This must not replace the default full-download setup.

## 7. Phase 4: Library Synchronization

Implement reliable synchronization between Cloudinary and the local library.

The application should periodically check whether a newer catalog version is available.

### Synchronization workflow

1. Retrieve the latest online manifest.
2. Compare its version with the local catalog version.
3. Identify new, modified, missing, and removed records.
4. Determine which image files actually need downloading.
5. Download only missing or changed assets.
6. Verify file checksums.
7. Update local metadata and database records.
8. Preserve user-created content.
9. Record synchronization results.

### Important synchronization rules

- Do not redownload unchanged wallpapers unnecessarily.
- Do not overwrite original files without explicit approval.
- Do not overwrite user-created derivatives.
- Do not destroy user edits.
- Do not automatically delete local images when they disappear from the online manifest.
- Preserve favorites and collections.
- Preserve editing history.
- Support interrupted downloads and retries.
- Allow users to check for updates manually.
- Provide configurable automatic update checks.

Keep application updates and wallpaper library updates as two separate processes.

Updating the application must not force users to download their wallpaper collection again.

## 8. Phase 5: GitHub Installer Distribution

Prepare the application for public Windows distribution through GitHub Releases.

A new user should be able to download the installer, run it, and install the application without needing Python, Node.js, or a development environment.

### Installer requirements

- Produce a proper Windows x64 installer.
- Bundle the desktop application.
- Bundle the required Python worker.
- Include all required runtime dependencies.
- Do not bundle the complete wallpaper collection.
- Do not require a separate Python installation.
- Provide a normal installation and uninstallation process.
- Support per-user installation where possible.
- Preserve user data when uninstalling unless the user explicitly chooses to remove it.

### GitHub Releases

Publish the installer through GitHub Releases.

Each release should include:

- Installer executable.
- Application version.
- Release notes.
- Installation instructions.
- Minimum Windows requirements.
- Installer checksum.
- Relevant update assets.

Use a consistent versioning strategy.

### Application updates

Implement the Tauri updater securely.

Requirements:

- Notify users when an application update is available.
- Display the new version and release notes.
- Allow users to install updates.
- Verify update signatures.
- Preserve wallpaper files.
- Preserve the local database.
- Preserve application settings.
- Preserve favorites, collections, and editing history.

Application updates must not overwrite or reset the user's local wallpaper library.

## 9. Phase 6: Local Storage and SQLite

Keep SQLite as the local operational database.

Store actual wallpapers on the user's computer, not inside SQLite.

Support:

- User-selected library locations.
- Local wallpaper records.
- File paths.
- Download status.
- Synchronization status.
- Categories and tags.
- Favorites.
- Collections.
- Editing history.
- Original and derivative relationships.
- Processing jobs.
- Application preferences.

### Database requirements

- Use stable IDs.
- Add database migrations.
- Protect existing records during upgrades.
- Handle missing files gracefully.
- Support database backup and recovery.
- Keep database references synchronized with actual files.
- Avoid unnecessary duplication of metadata.

The application must continue working without an internet connection after the wallpaper collection has been downloaded.

## 10. Phase 7: Existing Application Features Must Be Preserved

This project is not a replacement of the existing Wallpaper Collection Manager.

Cloud integration must extend the existing application without breaking its current features.

Preserve and test:

1. Dashboard and statistics.
2. Wallpaper Library.
3. Thumbnail display.
4. Grid and List views.
5. Search and filters.
6. Categories and tags.
7. Wallpaper quality analysis.
8. Duplicate detection.
9. Image Editor Studio.
10. Portrait-to-landscape conversion.
11. Batch Processing Studio.
12. Favorites and collections.
13. Device and monitor support.
14. Offline gallery and previews.
15. Catalog exports.
16. Automation and processing history.
17. Existing Python worker functionality.

All existing originals, converted images, metadata, and user-created content must remain intact.

## 11. Phase 8: Security, Licensing and Reliability

Implement security and reliability throughout the online integration.

### Security

- Never expose Cloudinary API secrets inside the desktop application.
- Never commit private credentials to GitHub.
- Use HTTPS for all online communication.
- Validate catalog data before processing it.
- Validate downloaded image files.
- Verify checksums.
- Protect against path traversal and unsafe filenames.
- Restrict filesystem operations to approved library locations.
- Do not execute downloaded content as code.
- Use secure update signatures.
- Protect privileged upload and deletion operations.

### Licensing

- Respect source website access rules.
- Respect copyright and redistribution licences.
- Do not distribute wallpapers without confirmed redistribution rights.
- Preserve attribution and licence information where required.
- Do not assume that Pinterest downloads are automatically redistributable.

### Reliability

Handle:

- Cloudinary outages.
- Network interruptions.
- Missing online assets.
- Invalid catalog files.
- Failed downloads.
- Insufficient local storage.
- Cloud storage limits.
- Bandwidth limits.
- Interrupted application updates.
- Corrupted local records.

The application should show understandable errors and provide safe recovery options.

## 12. Phase 9: Cloudinary Cost and Performance Management

Before uploading the complete collection, calculate the actual storage and expected usage.

The original project baseline was 846 wallpapers and approximately 532 MB. The latest worker report mentions 1,007 library items. Do not assume these are the same inventory or use the old storage figure without verification.

Calculate:

- Total approved original image storage.
- Total converted image storage.
- Thumbnail storage.
- Preview storage.
- Expected first-time download bandwidth.
- Expected monthly download bandwidth.
- Expected image transformation usage.
- Expected storage growth as new wallpapers are added.
- Estimated Cloudinary monthly costs.

Consider multiple user scenarios, such as 10, 50, 100, and 500 users downloading the complete collection.

Optimize thumbnails and previews for browsing while preserving full-quality original downloads.

Add clear monitoring and reporting for storage, bandwidth, and transformations.

Do not proceed with a large public upload until the storage and recurring cost estimates have been presented and approved.

## 13. Phase 10: Testing and Acceptance

Test the complete deployment process on a clean Windows machine or clean Windows profile.

Do not rely only on the developer's existing computer, because it may contain development files, cached assets, or an already configured library.

### Installer testing

Verify:

- A user can download the installer from GitHub.
- The installer works on a clean Windows installation.
- The application installs without a development environment.
- The bundled Python worker starts.
- The application can launch without the original development repository.

### First-launch testing

Verify:

- First-launch setup appears when no local library exists.
- Existing libraries are detected correctly.
- Users can choose their own storage location.
- Required storage is calculated correctly.
- The full approved collection downloads.
- Progress is displayed correctly.
- Downloads can pause and resume.
- Failed downloads can be retried.
- Interrupted downloads recover safely.

### Library testing

Verify:

- Every downloaded image passes checksum verification.
- All expected wallpaper records appear in SQLite.
- All thumbnails display correctly.
- Grid and List views work.
- Search, filtering, and sorting work.
- Original and converted versions are correctly linked.
- The application works offline after synchronization.

### Synchronization testing

Verify:

- New wallpapers are detected.
- Only missing or changed files are downloaded.
- Unchanged images are not downloaded again.
- Removed online records do not automatically delete local images.
- User edits and derivatives remain intact.
- Favorites and collections remain intact.

### Update testing

Verify:

- GitHub Releases can distribute a new application version.
- The updater verifies the update.
- Existing wallpaper files remain untouched.
- SQLite data remains intact.
- The application does not download the entire wallpaper collection again after an ordinary application update.

## 14. Final Implementation Order

Implement in the following order:

| Phase | Description |
|---|---|
| 0 | Audit the existing application, library, licensing, database, and storage requirements |
| 1 | Set up Cloudinary storage and asset organization |
| 2 | Create the online JSON catalog and version management |
| 3 | Build the secure administrative upload workflow |
| 4 | Implement first-launch setup and full collection download |
| 5 | Implement incremental library synchronization |
| 6 | Prepare GitHub installer distribution and secure application updates |
| 7 | Complete cost, security, performance, and reliability checks |
| 8 | Conduct clean-machine deployment and acceptance testing |

Do not skip phases or start uploading the complete collection before the audit and approval.

## 15. Developer Working Rules

1. Audit before implementing.
2. Do not rewrite working application functionality unnecessarily.
3. Preserve the existing application architecture where practical.
4. Preserve all original wallpapers and user data.
5. Never overwrite or delete original files automatically.
6. Keep Cloudinary secrets out of the desktop application.
7. Keep local library functionality independent of internet availability.
8. Use stable IDs and versioned catalogs.
9. Use checksum verification for downloaded assets.
10. Keep application updates separate from wallpaper library updates.
11. Test each phase before proceeding.
12. Update technical documentation when architecture changes.
13. Report changed files, test results, and outstanding issues.
14. Request approval before destructive operations, public uploads, or significant architecture changes.

## 16. First Task: Phase 0 Only

Begin with Phase 0.

Do not write implementation code, install new dependencies, upload wallpapers, move files, rename files, or modify the existing library yet.

Inspect the current project and report:

1. Existing application architecture.
2. Existing worker and database architecture.
3. Actual library inventory and storage size.
4. Reconciliation of the 846-image baseline and 1,007-item worker report.
5. Original, converted, thumbnail, and preview counts.
6. Existing catalog structure and metadata completeness.
7. Redistribution and licensing status.
8. Cloudinary storage requirements.
9. Expected bandwidth and recurring costs.
10. Proposed Cloudinary folder and asset structure.
11. Proposed JSON manifest schema.
12. Proposed first-launch download architecture.
13. Proposed synchronization architecture.
14. GitHub installer and update strategy.
15. Security risks.
16. Existing functionality that must be preserved.
17. Implementation dependencies and potential blockers.
18. Detailed phased implementation plan and acceptance criteria.

Present the findings and wait for approval before proceeding.

## Final Goal

Build a reliable Windows desktop application that users can install directly from GitHub.

After installation, users should be able to download the complete approved wallpaper collection from Cloudinary to their own computers, browse and manage their wallpapers offline, edit images, process wallpapers in batches, and receive new wallpaper collection updates without downloading everything again.

The application should maintain a clear separation between online storage, local storage, application updates, and user-created content.

The experience should be simple for new users while remaining reliable, secure, affordable to operate, and easy to maintain.