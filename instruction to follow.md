# MASTER DEVELOPMENT PROMPT
# Wallpaper Collection Manager

## 1. Project Overview

I want you to develop a complete, professional desktop application for managing, organizing, discovering, downloading, editing, processing, and browsing my wallpaper collection.

This is not simply an image downloader or a basic wallpaper gallery. It should become a full-featured wallpaper library management system with an integrated image editor, batch processing tools, intelligent organization, quality analysis, duplicate detection, multi-monitor wallpaper support, and automated library maintenance.

The application should provide a clean, modern, responsive desktop experience while keeping the wallpaper library accessible offline.

The application must be designed for Windows first, with an architecture that can support other desktop platforms in the future.

**The existing wallpaper collection and its processing tools are the foundation of this application. Do not discard, replace, or unnecessarily rewrite the existing implementation.**

Your responsibility is to build on the existing work, improve it, and turn it into a reliable long-term wallpaper management application.

---

# 2. Existing Project: Inspect and Preserve

The existing project already contains a substantial wallpaper collection and processing system.

The delivered baseline includes:

- 846 wallpapers, approximately 532 MB.
- 830 original images and 16 landscape-converted derivatives.
- 681 JPG, 123 PNG, and 42 WEBP files.
- 846-row CSV and JSON catalogs.
- 846 image thumbnails.
- 95 contact sheets.
- An offline HTML gallery.
- Existing image scanning, classification, deduplication, naming, processing, and QA scripts.
- A README documenting the existing organization and workflow.

Existing important files and folders include:

- `pinterest-4k-wallpapers/`
- `pins.json`
- `download.tsv`
- `scratch/`
- `tools/`
- `Wallpapers/`
- `Wallpapers/Wallpaper-Catalog/catalog.csv`
- `Wallpapers/Wallpaper-Catalog/catalog.json`
- `Wallpapers/Previews/gallery.html`
- `Wallpapers/Previews/Thumbs/`
- `Wallpapers/README.md`

The existing image organization includes:

- Desktop-Landscape
- Portrait-Mobile
- Ultra-Wide/21-9
- Other-Orientations
- Landscape-Converted
- By-Category

The current catalog contains image dimensions, resolution classification, orientation, aspect ratio, format, file size, source information, title, and original/converted status.

### Mandatory instructions

Before implementation:

1. Inspect the complete project structure.
2. Read the existing README and relevant documentation.
3. Inspect all existing Python scripts and their responsibilities.
4. Inspect the CSV and JSON catalogs.
5. Verify the actual number of images and their physical locations.
6. Inspect the existing image-processing and portrait-to-landscape conversion logic.
7. Identify which functions can be reused directly.
8. Identify existing limitations, technical debt, and areas requiring improvement.
9. Establish a reliable backup and recovery strategy.
10. Prepare a migration plan for integrating the existing library into the new application.

Do not assume that documentation accurately reflects the current filesystem. Verify everything.

Do not delete, overwrite, rename, or move existing files during reconnaissance.

The existing offline `gallery.html` must remain functional throughout development. It should continue to serve as a portable gallery even after the desktop application is introduced.

---

# 3. Recommended Technology Stack

Use the following technology direction unless the initial technical audit identifies a genuine compatibility or architectural reason to recommend an alternative.

Do not change the stack simply because another technology is fashionable.

## Desktop application

- Tauri 2: desktop application shell and native system integration.
- React: application interface.
- TypeScript: strict typing.
- Vite: frontend build tooling.
- Tailwind CSS: styling.
- Lucide React: interface icons.

## Image processing engine

Retain Python as the primary image-processing engine.

Recommended libraries:

- Pillow: image loading, conversion, resizing, EXIF handling, and basic editing.
- OpenCV: image analysis, image processing, and advanced similarity detection.
- NumPy: image calculations.
- ImageHash: perceptual hashing.
- scikit-image: optional image quality analysis.
- pytest: Python testing.

Do not rewrite the existing Python processing scripts without first evaluating their current functionality.

## Application data

- SQLite: application state, editing history, collections, processing jobs, and other operational metadata where necessary.
- Existing CSV and JSON catalogs: maintain as portable exports and compatible data sources during migration.

Do not migrate everything to SQLite without a documented reason and a verified migration process.

## Communication between application and processing engine

Use a controlled local Python worker process.

Prefer structured JSON messages over standard input/output for communication between the Tauri application and Python processing engine.

Avoid requiring an exposed local network server unless a specific feature genuinely requires it.

Package the Python worker with the desktop application so the user does not need to install or configure Python separately.

## Quality assurance

- Vitest and React Testing Library for frontend tests.
- pytest for Python tests.
- Integration tests for desktop-to-worker communication.
- Automated filesystem and image validation.

The application must work without an internet connection for all local library management, browsing, editing, and processing features.

Internet access should only be required for online source discovery, downloads, updates, or other features that genuinely need it.

---

# 4. Core Application Modules

Build the application around the following major modules.

## A. Dashboard

Create a useful overview of the entire wallpaper collection.

Display:

- Total wallpapers.
- Original images.
- Edited and converted images.
- Desktop wallpapers.
- Portrait/mobile wallpapers.
- Ultra-wide wallpapers.
- 4K images.
- 8K images.
- Full HD images.
- Other resolutions.
- Image formats.
- Total storage used.
- Number of categories.
- Favorites.
- Collections.
- Duplicate candidates.
- Images awaiting review.
- Failed or incomplete processing jobs.

Include visual statistics and useful shortcuts to the main modules.

Dashboard figures must come from the actual catalog or application database. Never use hardcoded statistics.

## B. Wallpaper Library

Create a complete library browser.

Features:

- Grid and list views.
- Large image previews.
- Search by filename, title, category, tags, and metadata.
- Filter by resolution.
- Filter by orientation.
- Filter by aspect ratio.
- Filter by image format.
- Filter by category.
- Filter by original or converted status.
- Filter by source.
- Sort by name, date added, resolution, file size, and other useful metadata.
- Multi-select images.
- Select all visible results.
- Select images across multiple pages or filtered results.
- Open image details.
- View image dimensions and metadata.
- Open the original file location.
- Copy image paths.
- Export selected image information.
- Add to favorites and collections.
- Open selected images in the Editor Studio.

Provide a proper image detail panel with:

- Preview.
- Filename.
- Dimensions.
- Resolution classification.
- Orientation.
- Aspect ratio.
- File format.
- File size.
- Category and tags.
- Source URL.
- Original/converted status.
- Related derivatives.
- Processing history.

## C. Intelligent Image Classification

Improve the existing classification system.

Automatically classify wallpapers using available information such as:

- Filename.
- Image dimensions.
- Source title.
- Source description.
- Tags.
- Image content.
- Existing category overrides.

Support the existing categories:

- Dark
- Nature
- Anime
- Cars
- Animals
- Abstract
- Gaming
- Fantasy
- Portraits
- Cityscapes
- Space
- Quotes
- Technology
- Minimalist
- Luxury
- Sports
- Architecture
- Uncategorized

Allow users to create additional categories and subcategories.

Automatically suggest tags where possible.

Every automatic classification should have a confidence score.

Low-confidence classifications should enter a review queue instead of being silently accepted.

Manual category and tag changes must take priority over automatic suggestions.

---

# 5. Wallpaper Sources and Download Manager

Build an extensible source discovery and download system.

The application should support multiple wallpaper sources through separate source adapters rather than hardcoding one downloader for every website.

### Approved sources to integrate

1. Pinterest.
2. Magnific:
   https://www.magnific.com/free-photos-vectors/4k-wallpaper-1920x1080?log-in=google
3. HDQwalls:
   https://hdqwalls.com
4. Wallhaven.
5. Unsplash.
6. Pexels.
7. Additional reputable wallpaper sources that can be legally and reliably accessed.

The developer should inspect each source's current website structure, available APIs, access requirements, and terms before implementing its integration.

Do not assume every website supports direct downloads, public APIs, or automated scraping.

Respect website terms, robots restrictions, copyright, licensing, authentication requirements, and rate limits. Do not bypass access controls, login restrictions, CAPTCHAs, or anti-bot protections.

If a source cannot be integrated reliably or legally, document the limitation and provide a supported manual import option.

### Download requirements

- Download the highest-resolution original file genuinely available.
- Prefer original file downloads over compressed previews or thumbnails.
- Never trust a filename or website label as proof of resolution.
- Measure actual downloaded dimensions.
- Record the original source URL.
- Record the source page or pin URL where available.
- Record source title and author where available.
- Record licensing information only when verified.
- Preserve the original file format where practical.
- Detect failed, incomplete, and corrupted downloads.
- Support retry and resume.
- Avoid downloading the same file repeatedly.
- Support download queues.
- Allow users to pause, resume, and cancel downloads.
- Show download progress.
- Allow users to review discovered images before downloading.
- Allow users to select individual images or download approved batches.

Never automatically add every discovered image to the permanent library without passing it through the validation and duplicate-checking process.

---

# 6. Image Quality Analysis

Create a quality assessment system.

Inspect:

- Actual width and height.
- Pixel count.
- Aspect ratio.
- File format.
- File size.
- EXIF information.
- Color profile where available.
- Blur and sharpness.
- Compression artifacts.
- Possible upscaling.
- Corruption.
- Unusual orientation.
- Image quality suitability for desktop and mobile devices.

Use actual image dimensions for resolution classification.

Suggested resolution classes:

- 8K.
- 4K.
- Full HD.
- Other resolutions.

Make the classification rules explicit and consistent.

Do not label an image as genuine 4K or 8K simply because the filename or source title contains those words.

Do not represent AI-upscaled or resized images as genuine original 4K/8K downloads.

Maintain separate metadata for original dimensions and processed output dimensions.

Allow users to filter wallpapers by quality and resolution.

Low-quality images should be flagged, not automatically deleted.

---

# 7. Advanced Duplicate Detection

Improve the existing duplicate detection system.

Support:

1. Exact file matching using MD5 or SHA-256.
2. Perceptual hash matching.
3. Difference hash matching.
4. Similarity detection for resized versions.
5. Similarity detection for recompressed versions.
6. Crop-resistant similarity detection.
7. Optional visual feature-based matching.

The system should identify:

- Exact duplicates.
- Resized duplicates.
- Recompressed duplicates.
- Cropped variants.
- Very similar versions.
- Potentially related images.

Do not treat every visually similar wallpaper as a duplicate.

For uncertain matches, display a side-by-side comparison.

Show:

- Both previews.
- Dimensions.
- File sizes.
- Formats.
- Similarity score.
- Source information.

Allow the user to choose which copy to retain.

When recommending a preferred copy, consider:

- Pixel dimensions.
- Image quality.
- File integrity.
- Original source availability.
- Compression.
- File size.

Never automatically delete duplicate files.

The default action should be to mark duplicates, record the relationship, and allow the user to review them.

---

# 8. Device and Multi-Monitor Management

Make the library useful for different display configurations.

Support:

- Desktop 16:9.
- Desktop 16:10.
- Ultra-wide 21:9.
- Super ultra-wide 32:9.
- Portrait desktop monitors.
- Mobile portrait.
- Tablet.
- Custom resolutions.
- Dual-monitor setups.
- Triple-monitor setups.
- Mixed monitor resolutions.
- Mixed monitor orientations.

Allow users to create and save custom monitor profiles.

For example:

- Main monitor: 3840 × 2160.
- Secondary monitor: 1920 × 1080.
- Third monitor: 2560 × 1440.

Provide wallpaper suitability recommendations based on the actual display dimensions.

### Multi-monitor wallpaper features

- Find wallpapers matching a monitor profile.
- Find panoramic images suitable for multiple monitors.
- Create continuous multi-monitor wallpaper layouts.
- Create matched wallpaper sets for separate monitors.
- Preview how an image will appear across the monitors.
- Support different wallpaper choices for different monitors.
- Detect images that are too small for a selected display.
- Show when a wallpaper may require cropping or extension.

Do not stretch images to force them into a monitor's aspect ratio.

---

# 9. ADDITIONAL APPROVED REQUIREMENT: WALLPAPER EDITOR AND BATCH PROCESSING STUDIO

This module is an approved and required part of the application.

It must be integrated into the main desktop application, not implemented as an unrelated external utility.

The objective is to provide a practical image-editing environment for individual wallpapers and large batches of wallpapers.

The editing engine must be designed so individual editing and batch processing use the same tested processing functions.

## A. Individual Wallpaper Editor

Users must be able to open any wallpaper in an editing workspace.

Provide:

### Rotation

- Rotate 90° clockwise.
- Rotate 90° counterclockwise.
- Rotate 180°.
- Custom rotation angle.
- Automatically correct EXIF orientation.
- Manual orientation correction.

### Transformations

- Flip horizontally.
- Flip vertically.
- Resize.
- Fit to canvas.
- Fill canvas.
- Crop.
- Adjust aspect ratio.
- Extend canvas.
- Change background.
- Basic brightness and contrast adjustments.
- Basic saturation adjustments.
- Optional image optimization.

### Aspect ratio presets

Include:

- 16:9.
- 16:10.
- 21:9.
- 32:9.
- 9:16.
- 4:3.
- 1:1.
- Custom dimensions.

### Editing experience

- Before-and-after preview.
- Zoom.
- Pan.
- Fit to screen.
- Undo.
- Redo.
- Reset edits.
- Preview output dimensions.
- Preview estimated output file size where practical.
- Save as a new derivative.
- Preserve the original image.
- Show the original and edited versions together.

The editor should have a clean and practical interface, not an unnecessarily complicated professional photo-editing interface.

## B. Automatic Portrait Image Detection

This is one of the most important requirements.

The application must scan the wallpaper library and automatically identify portrait-oriented images that could potentially be suitable for desktop wallpaper conversion.

The system should:

1. Scan all library images.
2. Read actual image dimensions.
3. Apply EXIF orientation correctly before determining the displayed orientation.
4. Identify portrait-oriented images.
5. Identify already converted images.
6. Identify images with existing landscape derivatives.
7. Identify images that are too small for the selected desktop output.
8. Identify images that may be suitable for landscape conversion.
9. Generate a review list with thumbnails.
10. Recommend suitable desktop output dimensions.

Provide an option to automatically select all eligible portrait images.

Also allow users to manually select individual images.

### Important distinction: Rotation versus landscape conversion

Do not confuse portrait-to-landscape conversion with rotating an image.

A normal portrait photograph must not be rotated sideways simply because it is portrait-oriented.

The system must distinguish:

- A correctly oriented portrait image.
- A genuinely sideways image.
- An image with an incorrect EXIF orientation.
- An image requiring landscape canvas extension.

Only correct genuine orientation problems through EXIF correction or a confirmed manual rotation.

For normal portrait images, create a landscape derivative while keeping the subject upright.

## C. Portrait-to-Landscape Conversion

The default conversion method should reuse and improve the existing portrait-to-landscape processing technique.

The existing implementation places the original portrait image in the centre of a landscape canvas and uses a blurred, darkened copy of the same image to fill the surrounding background.

Use this as the default conversion method.

The process must:

- Keep the original subject upright.
- Preserve the complete subject.
- Avoid stretching.
- Avoid unnecessary cropping.
- Maintain image proportions.
- Create a separate landscape derivative.
- Preserve the original portrait image.
- Record the relationship between the original and derivative.

### Additional conversion methods

Provide optional methods:

1. Blurred background extension.
2. Solid background.
3. Gradient background.
4. Smart crop, with a preview and subject-preservation checks.
5. Optional AI outpainting, if a suitable model or service is available.

AI-generated extensions must be clearly identified as generated content.

AI outpainting must be optional and must not require an internet connection for the basic editor functionality.

Do not claim that a generated or upscaled image contains genuine original image detail that was not present in the source.

## D. Batch Processing

Users must be able to select multiple wallpapers and apply editing operations to them in one operation.

Support batches of 10, 50, 100, or more images, depending on available memory and processing capacity.

### Batch selection methods

Allow users to select images using:

- Automatic portrait detection.
- Landscape detection.
- Sideways or EXIF orientation issues.
- Resolution filters.
- Aspect ratio filters.
- Category filters.
- Unconverted images.
- Images without existing derivatives.
- Manual thumbnail selection.
- Select all visible results.
- Select by folder.
- Exclusion selection.

### Batch actions

Support:

- Rotate clockwise.
- Rotate counterclockwise.
- Rotate 180°.
- Correct EXIF orientation.
- Horizontal flip.
- Vertical flip.
- Resize.
- Crop.
- Convert aspect ratio.
- Portrait-to-landscape conversion.
- Canvas extension.
- Background processing.
- Image optimization.
- Thumbnail generation.
- Preview generation.

Users must be able to choose the output dimensions and processing method before starting a batch.

### Batch preview and confirmation

Before processing, display:

- Number of selected images.
- Image thumbnails.
- Original dimensions.
- Planned output dimensions.
- Selected operation.
- Estimated storage requirements.
- Images that will be skipped.
- Images requiring manual review.

Require confirmation before executing a batch.

### Batch processing controls

- Processing progress.
- Number completed.
- Number remaining.
- Number failed.
- Number skipped.
- Pause where technically safe.
- Resume interrupted jobs.
- Cancel processing.
- Retry failed items.
- View individual error messages.
- Export a processing report.

The application must not become unresponsive during large batch operations.

Use background workers and controlled concurrency.

## E. Editing History and Derivative Management

For every edited image, maintain:

- Original image ID.
- Derivative image ID.
- Operation performed.
- Output dimensions.
- Processing method.
- Date processed.
- Processing settings.
- Output file location.
- Processing status.

Allow users to:

- View original and edited versions.
- View all derivatives of an image.
- Reopen an existing derivative for editing.
- Create another derivative.
- Restore the original as the preferred library version.
- Recreate an output using saved processing settings.

Never overwrite an original image.

Never automatically delete an older derivative.

## F. Recommended Batch Presets

Include presets such as:

- Portrait to 4K Desktop.
- Portrait to 8K Desktop.
- Portrait to 21:9 Ultra-Wide.
- Portrait to 32:9 Super Ultra-Wide.
- Correct EXIF Orientation.
- Optimize Existing Wallpapers.
- Generate Missing Thumbnails.
- Generate Missing Previews.
- Resize for Mobile.
- Resize for Desktop.

Presets should have editable settings.

---

# 10. Gallery and Discovery Experience

The desktop application should provide a richer gallery than the existing HTML gallery while preserving the original offline gallery.

Features:

- Responsive masonry or grid layout.
- Search.
- Advanced filters.
- Category browsing.
- Resolution browsing.
- Aspect ratio browsing.
- Favorites.
- Collections.
- Recently added.
- Recently edited.
- Random wallpaper discovery.
- Similar wallpapers.
- Fullscreen viewing.
- Keyboard navigation.
- Image comparison.
- Device preview.
- Monitor-profile preview.
- Open in Editor Studio.
- Download original.
- View image metadata.
- Open source page where available.

The application should feel fast when browsing thousands of images.

Use thumbnail loading, lazy loading, pagination or virtualization where appropriate.

Do not load every full-resolution image into memory at once.

---

# 11. Favorites and Collections

Allow users to:

- Favorite wallpapers.
- Create custom collections.
- Rename collections.
- Add and remove wallpapers.
- Organize collections by theme.
- Create smart collections using filters.
- Export collection lists.
- View collection statistics.

Examples:

- My Desktop Wallpapers.
- Dark Wallpapers.
- Anime Collection.
- Cars.
- Nature.
- Ultra-Wide.
- 4K Favorites.
- Portrait Wallpapers.

Collections must reference stable wallpaper IDs rather than relying only on filenames.

---

# 12. Automation and Library Maintenance

Create an automation system that can process newly imported or downloaded images.

Recommended workflow:

1. Discover or import image.
2. Download or copy image.
3. Validate file integrity.
4. Measure dimensions.
5. Read EXIF and orientation.
6. Calculate image hashes.
7. Check duplicates.
8. Assess quality.
9. Classify image.
10. Generate tags.
11. Determine device suitability.
12. Place image in the appropriate library location.
13. Update catalog.
14. Generate thumbnail.
15. Generate previews.
16. Run QA checks.
17. Report the result.

Support incremental processing.

Do not rescan and rebuild the entire library unnecessarily when only a few new images have been added.

The automation system should support:

- Queue management.
- Pause and resume.
- Retry.
- Failed-job reporting.
- Processing history.
- Review queues.
- Disk-space checks.
- Rate limiting.
- Configurable concurrency.
- Safe cancellation.
- Recovery after application crashes.

Never silently ignore failed operations.

---

# 13. Source Metadata and Licensing

Improve source tracking.

Where available and verified, store:

- Source website.
- Source page URL.
- Original image URL.
- Pin URL.
- Image title.
- Author or creator.
- License.
- Attribution requirements.
- Date downloaded.
- Download status.

The existing collection has records with missing source URLs.

Attempt to recover missing metadata from the existing manifests, `pins.json`, `download.tsv`, and other source records.

Do not invent missing URLs, authors, or licensing details.

Use explicit values such as:

- Unknown.
- Not provided.
- Not verified.
- Not applicable.

Keep generated derivatives linked to their original source records.

---

# 14. Image Optimization and Processing

Provide optional image optimization tools.

Support:

- JPEG optimization.
- PNG optimization.
- WebP output.
- AVIF output where compatible.
- Thumbnail optimization.
- Preview generation.
- Color profile handling.
- EXIF correction.
- Metadata preservation options.

Always distinguish between:

- Original image.
- Edited derivative.
- Optimized copy.
- Thumbnail.
- Preview.

Do not overwrite original files.

Do not silently remove important metadata.

Allow users to choose whether metadata should be preserved or stripped from generated copies.

Keep original and processed dimensions separately in the catalog.

---

# 15. User Interface and Experience

The application should look and feel like a polished modern desktop product.

Design direction:

- Clean interface.
- Professional dark and light themes.
- Clear navigation.
- Consistent spacing.
- Good typography.
- Useful empty states.
- Clear loading states.
- Informative error states.
- Accessible controls.
- Keyboard support.
- Responsive layouts.
- Lucide icons.

Suggested main navigation:

1. Dashboard.
2. Library.
3. Discover.
4. Downloads.
5. Editor Studio.
6. Batch Processing.
7. Duplicates.
8. Categories.
9. Collections.
10. Devices and Monitors.
11. Automation.
12. Reports.
13. Settings.

The final navigation structure may be improved if a better information architecture is identified.

Do not overload the interface with unnecessary buttons or information.

The most frequently used actions should be easy to find.

Before implementing the complete UI, prepare the proposed information architecture and key screen layouts for review.

Do not make major unapproved changes to the visual direction after approval.

---

# 16. Application Security and Data Safety

The application must be designed with safety and reliability as priorities.

Requirements:

- Validate imported files.
- Restrict file operations to approved library locations unless the user explicitly selects another location.
- Protect against path traversal.
- Validate filenames and extensions.
- Handle malformed image files safely.
- Avoid executing downloaded content.
- Do not expose unnecessary local services.
- Store credentials securely if authentication is ever required.
- Never store website passwords in plain text.
- Use safe download handling.
- Apply sensible network timeouts.
- Respect download permissions and source restrictions.
- Maintain logs without exposing sensitive information.

### Non-negotiable file safety rules

1. Never delete an original automatically.
2. Never overwrite an original.
3. Never perform destructive bulk operations without explicit confirmation.
4. Never rename or move large groups of files without a verified backup and a reversible migration plan.
5. Generate edited images as separate derivatives.
6. Verify output files before registering them in the catalog.
7. Keep a record of all processing operations.
8. Support recovery after interrupted operations.
9. Do not silently discard failed or unrecognized files.
10. Do not make destructive assumptions based on duplicate scores.

---

# 17. Catalog and Stable Identity

Introduce stable wallpaper IDs that do not change when filenames or folder locations change.

Maintain relationships between:

- Original images.
- Converted images.
- Edited derivatives.
- Optimized copies.
- Thumbnails.
- Previews.
- Duplicate candidates.
- Collections.

The catalog must remain accurate after every import, edit, conversion, rename, or supported library operation.

Continue supporting CSV and JSON exports.

Do not allow the desktop application and existing scripts to maintain conflicting versions of the same metadata.

Establish a clear source of truth and a safe synchronization process.

---

# 18. Reports and Analytics

Provide reports for:

- Total library size.
- Number of images by category.
- Number by resolution.
- Number by orientation.
- Number by format.
- Number of originals and derivatives.
- Duplicate candidates.
- Low-quality images.
- Images missing source information.
- Images awaiting classification.
- Processing failures.
- Disk usage.
- Download history.
- Editing history.

Allow exporting reports in CSV and JSON.

---

# 19. Documentation

Maintain clear project documentation.

Required documentation:

- README.
- Installation and setup.
- Architecture overview.
- Folder structure.
- Database schema.
- Catalog schema.
- Processing engine documentation.
- Source integration documentation.
- Image editing documentation.
- Batch processing documentation.
- Backup and recovery guide.
- Troubleshooting guide.
- Testing guide.
- Build and packaging guide.

Document decisions that affect compatibility with the existing wallpaper library.

---

# 20. IMPLEMENTATION PLAN

Follow the phases below in order.

Do not attempt to build every feature at once.

Each phase must have:

- Scope.
- Tasks.
- Expected deliverables.
- Tests.
- Acceptance criteria.
- Known risks.
- Completion report.

Do not proceed to a new major phase while critical failures remain in the previous phase.

## Phase 0: Full Audit, Backup and Technical Planning

Start with a read-only audit.

Tasks:

1. Inspect the entire repository.
2. Verify the existing 846-image library.
3. Inspect all processing scripts.
4. Inspect the catalogs and metadata.
5. Verify the existing gallery.
6. Test the current image-processing pipeline.
7. Identify reusable code.
8. Check installed dependencies and version compatibility.
9. Identify technical risks.
10. Prepare backup and recovery procedures.
11. Propose the final architecture.
12. Prepare a migration plan.

Deliverables:

- Technical audit report.
- Existing functionality report.
- Reusable components report.
- Architecture proposal.
- Dependency compatibility report.
- Backup plan.
- Migration plan.
- Detailed development roadmap.

**Acceptance criteria:** No existing files have been modified, moved, renamed, or deleted. The report accurately describes the actual project.

Stop and request approval before implementation.

## Phase 1: Application Foundation

Build:

- Tauri 2 desktop shell.
- React and TypeScript frontend.
- Vite configuration.
- Tailwind CSS.
- Navigation structure.
- Theme system.
- Python worker integration.
- Application settings.
- Logging.
- Error handling.

Deliverables:

- Launchable desktop application.
- Working navigation.
- Working Python communication.
- Basic settings screen.
- Initial application documentation.

Acceptance criteria:

- Application launches successfully.
- Python worker can be started and stopped safely.
- Worker communication handles errors.
- Application can run offline.
- Existing wallpaper files remain untouched.

## Phase 2: Existing Library Integration

Build the library import and migration system.

Tasks:

- Read existing CSV and JSON catalogs.
- Register existing wallpapers.
- Preserve stable file references.
- Create or assign stable wallpaper IDs.
- Register original and converted relationships.
- Integrate existing thumbnails.
- Integrate existing category information.
- Preserve duplicate records.
- Generate a migration report.
- Verify every registered image exists.

Acceptance criteria:

- Existing library is accessible in the application.
- All 846 baseline entries are accounted for.
- Original and derivative relationships are retained.
- Existing HTML gallery remains functional.
- No original files are modified.

## Phase 3: Dashboard and Library Browser

Build:

- Dashboard.
- Statistics.
- Image grid.
- Search.
- Filters.
- Sorting.
- Multi-selection.
- Detail panel.
- Image preview.
- Favorites and collections foundation.

Acceptance criteria:

- Dashboard statistics reflect actual data.
- Search and filters return accurate results.
- Multi-selection works.
- Large collections remain responsive.
- Image details display correct metadata.

## Phase 4: Image Scanning and Quality Analysis

Build:

- Image inventory.
- Dimension measurement.
- EXIF handling.
- Orientation analysis.
- Format detection.
- Quality metrics.
- Resolution classification.
- Device suitability checks.
- Review queues.

Acceptance criteria:

- Actual dimensions are measured.
- EXIF orientation is handled correctly.
- Resolution labels are not inferred from filenames.
- Invalid images are reported.
- Existing files remain unchanged.

## Phase 5: Advanced Duplicate Detection

Build:

- Exact hashing.
- Perceptual hashing.
- Near-duplicate detection.
- Resized image detection.
- Recompression detection.
- Crop-resistant similarity where practical.
- Comparison interface.
- Duplicate review queue.

Acceptance criteria:

- Exact duplicates are detected.
- Similarity scores are visible.
- Uncertain matches are reviewable.
- No files are automatically deleted.
- Duplicate decisions are recorded.

## Phase 6: Classification and Metadata Management

Build:

- Category management.
- Subcategories.
- Automatic tagging.
- Classification confidence.
- Manual overrides.
- Source metadata.
- Metadata correction.
- Review queue.

Acceptance criteria:

- Existing classifications are preserved.
- Manual changes take priority.
- Low-confidence results are flagged.
- Unknown metadata is not invented.

## Phase 7: Device and Multi-Monitor Management

Build:

- Device profiles.
- Custom monitor dimensions.
- Aspect ratio support.
- Desktop and mobile suitability.
- Ultra-wide support.
- Multi-monitor matching.
- Panoramic layouts.
- Wallpaper preview across monitors.

Acceptance criteria:

- Users can create custom monitor profiles.
- Suitability calculations use actual dimensions.
- Multi-monitor previews use the correct dimensions.
- No automatic stretching occurs.

## Phase 8: Wallpaper Editor and Batch Processing Studio

This phase implements the Additional Approved Requirement.

Build the shared image-processing engine first, followed by the editing interface.

Tasks:

1. Implement individual image rotation.
2. Implement EXIF correction.
3. Implement flip operations.
4. Implement cropping.
5. Implement resizing.
6. Implement aspect ratio conversion.
7. Implement canvas extension.
8. Implement blurred-background extension.
9. Reuse and improve the existing portrait-to-landscape conversion.
10. Implement automatic portrait detection.
11. Implement portrait suitability recommendations.
12. Build individual editing interface.
13. Build batch selection interface.
14. Implement batch processing.
15. Implement progress reporting.
16. Implement cancellation and recovery.
17. Implement derivative management.
18. Implement editing history.
19. Implement reusable batch presets.

Acceptance criteria:

- Individual editing works.
- Multiple images can be edited in one batch.
- Portrait images can be automatically detected.
- Users can manually approve or reject conversion candidates.
- Normal portrait images are never rotated sideways automatically.
- Original images remain unchanged.
- Derivatives are correctly linked to originals.
- Batch jobs can report failures and resume safely.
- Output dimensions and file integrity are verified.
- The application remains responsive during processing.

## Phase 9: Download and Discovery System

Build:

- Source adapter architecture.
- Pinterest integration.
- Magnific integration.
- HDQwalls integration.
- Wallhaven integration.
- Unsplash integration.
- Pexels integration.
- Additional approved sources where practical.
- Download queue.
- Download progress.
- Retry and resume.
- Source metadata.
- Licensing information.
- Duplicate checks before import.

Acceptance criteria:

- Source restrictions are respected.
- Original/highest available image files are preferred.
- Actual image dimensions are verified.
- Failed downloads are reported.
- Downloads are not automatically registered as approved library items without validation.
- Users can manually import images when a source cannot be integrated.

## Phase 10: Gallery and Discovery Enhancements

Build:

- Advanced gallery.
- Favorites.
- Collections.
- Similar wallpapers.
- Random discovery.
- Fullscreen viewer.
- Image comparison.
- Device previews.
- Keyboard navigation.
- Original download.
- Editor integration.

Acceptance criteria:

- Gallery works offline.
- Search and filters work correctly.
- Large collections remain responsive.
- Existing HTML gallery remains usable.

## Phase 11: Automation and Library Maintenance

Build:

- Incremental scanning.
- Import pipeline.
- Processing queue.
- Automatic classification.
- Duplicate checks.
- Quality checks.
- Thumbnail generation.
- Preview generation.
- Catalog synchronization.
- Error reporting.
- Job recovery.

Acceptance criteria:

- New images can be processed without rebuilding the entire library.
- Interrupted jobs can recover safely.
- Errors are logged.
- Catalog records remain synchronized.
- No original files are overwritten.

## Phase 12: Reports, Analytics and Final QA

Build:

- Library statistics.
- Storage reports.
- Duplicate reports.
- Quality reports.
- Processing reports.
- Download reports.
- Metadata completeness reports.
- CSV and JSON exports.

Run:

- Unit tests.
- Integration tests.
- Image processing tests.
- Filesystem safety tests.
- Migration tests.
- Performance tests.
- Offline tests.
- Packaging tests.

Acceptance criteria:

- No missing catalog files.
- No unexplained orphan files.
- No corrupted generated outputs.
- No accidental original-file modifications.
- All critical features pass their tests.
- The application can be installed and launched on a clean supported Windows environment.

## Phase 13: Packaging, Documentation and Release

Build:

- Windows installer.
- Application packaging.
- Python worker packaging.
- Application icon and metadata.
- Version information.
- Installation guide.
- Backup and recovery documentation.
- Release notes.

Acceptance criteria:

- Application installs successfully.
- Application launches without requiring a separate Python installation.
- Offline features work.
- Existing library remains accessible.
- Backup and recovery procedures are documented and tested.

---

# 21. Development Rules

These rules apply throughout the entire project.

1. Do not rush implementation.
2. Do not skip the initial audit.
3. Do not rewrite working functionality without a clear reason.
4. Do not introduce unnecessary dependencies.
5. Do not build duplicate systems when existing functionality can be reused.
6. Do not modify the existing library without an approved migration plan.
7. Do not delete or overwrite original images.
8. Do not invent image metadata.
9. Do not claim that upscaled images are genuine original 4K or 8K.
10. Do not rotate normal portrait images sideways.
11. Do not stretch images to force an aspect ratio.
12. Do not make major UI changes without review.
13. Keep the application usable offline.
14. Keep the processing engine independent from the frontend.
15. Make operations reversible wherever possible.
16. Keep logs for imports, downloads, editing, conversions, and migration.
17. Test each major feature before proceeding.
18. Update documentation as the implementation changes.
19. Use stable IDs for wallpapers and their derivatives.
20. Preserve compatibility with the existing offline gallery and CSV/JSON exports.

### Development workflow

Work phase by phase.

At the beginning of each phase:

- Explain what will be implemented.
- Identify the files and modules involved.
- Explain what existing functionality will be reused.
- Identify potential risks.

During implementation:

- Keep changes focused.
- Avoid unrelated refactoring.
- Run the relevant tests.
- Report any failures honestly.

At the end of each phase:

- Summarize completed work.
- List files created or modified.
- Report tests and results.
- Report known limitations.
- Confirm that original images remain safe.
- State whether the phase acceptance criteria have been met.

Do not silently proceed when a major requirement cannot be met.

If a technical limitation requires a change to the architecture, explain the reason and present the alternative before proceeding.

---

# 22. FIRST TASK: BEGIN WITH PHASE 0

Do not start building the application immediately.

Your first assignment is to complete Phase 0: Full Audit, Backup and Technical Planning.

Do not write application code, install dependencies, download wallpapers, rename files, move files, or modify existing project files during this first task.

Inspect the project and report:

1. Current project structure.
2. Existing scripts and what each one does.
3. Current library status and actual image count.
4. Existing catalog structure.
5. Existing gallery functionality.
6. Current image-processing capabilities.
7. Existing portrait-to-landscape conversion implementation.
8. Existing duplicate detection capabilities.
9. Existing limitations and technical debt.
10. Recommended application architecture.
11. Recommended folder structure for the new application.
12. Recommended database and migration approach.
13. Dependency and version compatibility.
14. Features that can be reused.
15. Features that need to be built.
16. Backup and recovery strategy.
17. Implementation risks.
18. Detailed Phase 1 implementation tasks.
19. Phase-by-phase acceptance criteria.

Finish by presenting your audit report and implementation roadmap.

**Stop after Phase 0 and wait for my approval before making any changes.**