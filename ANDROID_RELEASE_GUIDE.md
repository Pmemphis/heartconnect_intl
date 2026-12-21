# HeartConnect Global Android release guide

## Current architecture and status

The Django service remains the backend at `https://heartconnect-global.bg5.net`. The Android shell uses Capacitor and loads that site over HTTPS; Django, database credentials, payment credentials, and private member files are not bundled in the app. The package ID is `com.heartconnect.global`. Confirm package ID availability in Android distribution channels before publishing; package IDs cannot be changed after users receive an app.

The repository now contains the generated Capacitor `android/` platform. Install a supported JDK (17 is recommended for this Android Gradle Plugin) and Android SDK Platform 35 / Build Tools. Configure `JAVA_HOME` to the JDK root and Android Studio's SDK location, then from this directory run:

```sh
npm install
npx cap sync android
npx cap open android
```

Android Studio can then build the project. A working `android/` platform is required before the npm release scripts are available. Confirm the configured production domain and Android behavior in an emulator and physical device, especially sign-in/session cookies, payment redirects, uploads, downloads, back navigation, and external links.

## Versioning

Set `versionName` and an increasing integer `versionCode` in `android/app/build.gradle` for each release. Keep the web backend compatible with installed app versions. Set Django `ANDROID_APP_VERSION` to the published version and `ANDROID_APK_URL` to the direct URL of the APK asset in its GitHub Release. The download page deliberately shows no download button while that setting is empty. Set `ANDROID_MIN_VERSION` to match the Android SDK minimum configured in the generated project.

## Signing safely

Create a release keystore on a trusted machine and keep an encrypted backup in a separate secure location. Never commit the keystore, passwords, or signing properties. The repository ignores `android/key.properties` and keystore files. For command line builds, create `android/key.properties` locally with `storeFile`, `storePassword`, `keyAlias`, and `keyPassword`, then run `gradlew.bat assembleRelease` or `gradlew.bat bundleRelease` from the `android` directory. Use Android Studio's **Build > Generate Signed Bundle / APK** wizard as an alternative. Do not put credentials in `build.gradle`, GitHub source, or this guide. Losing the signing key can prevent updates to the same Android application.

## Build artifacts

In Android Studio choose **Build > Generate Signed Bundle / APK**, select **APK** for free direct distribution, and **Android App Bundle** for a possible future Play release. Select the release build variant and sign with the release key. Review Android Studio's output path, normally `android/app/build/outputs/apk/release/app-release.apk` and `android/app/build/outputs/bundle/release/app-release.aab`. Do not publish an unsigned or debug-signed artifact. Record a SHA-256 checksum for the APK and retain the exact signed artifacts.

## GitHub Releases publishing

Create a version tag such as `v1.0.0`, then create a GitHub Release for that tag. Attach the signed APK, release notes, and a text file containing its SHA-256 checksum. The repository's GitHub URL and release do not exist in the inspected project, so the release must be created in the actual owner repository. Copy the direct APK asset URL into production `ANDROID_APK_URL`, set `ANDROID_APP_VERSION`, and redeploy Django. Verify the download page links to that asset and the downloaded checksum matches before announcing it. Keep the AAB for any future store submission.

## User installation

Users open the official HeartConnect Android download page, download its APK, open the file, allow the browser or file manager to install unknown apps if Android asks, then review and install. They can revoke that source permission after installation. Users can continue using the web application without installing the APK.

## Website PWA

The Django site serves `/manifest.json`, `/service-worker.js`, and `/offline/`. The worker caches only same-origin static assets and the generic offline fallback; it does not cache navigation responses or private account, conversation, booking, or payment data. PWA installation requires HTTPS. The site icon is provided in SVG form. Verify install prompts and browser support on target devices.

## Before public distribution

The project has no configured privacy-policy URL, no GitHub repository/release URL in its checked-in configuration, and no APK signing key. Add the real privacy policy and link, create the GitHub release, set the release URL environment values, generate the signed APK, and run the user-flow checks against production or a safe staging environment. Confirm Android file chooser behavior and external payment return flows on devices. The current local build environment also has an invalid `JAVA_HOME`; point it to an existing JDK before Gradle builds.
