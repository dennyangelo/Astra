# Astra & Astra Link — Custom Launcher for QF001 / K706 (UIS7862A)

**Astra** (`com.astra.dash`) is a custom, OLED-black & neon-red (`#FF0000`) automotive launcher and head-unit suite built specifically for **QF001 / ROCO K706 (UIS7862A)** vertical Android head units, paired with **Astra Link** (`AstraLink.apk`) on your phone.

---

## Key Features

- **Pure Neon Red & OLED Black UI**
  - Custom Opel Blitz startup splash animation, `#000000` pitch-black backgrounds, and `#FF0000` neon-red accents across all tiles, dialogs, and overlays.
- **Embedded 3D WebGL Car Modals (No Separate Modal App Needed)**
  - Real-time 3D Opel Astra **Door Open** and **Seatbelt** WebGL modals built directly into Astra (`app/src/main/assets/astra3d/`).
  - Door modal stays visible as long as any door/bonnet/tailgate is open; seatbelt modal triggers while parked or driving.
  - All 3D modal toggles (**3D Deur-modal**, **3D Gordel-modal**, **Tikken om modal te sluiten**, **Gordel-modal ook bij stilstand**, plus **Preview** & **Test Gordel (Uit)**) live inside **Astra Settings → Alerts → 3D Modal**.
- **Astra Link (`AstraLink.apk`) — Direct 1:1 Head Unit Sync (No Screen-Streaming Android Auto)**
  - **YouTube & YT Music Cast Sync:** Tap a video or track on your phone to resolve its direct URL, pause/mute the phone speaker, and auto-play it in the native YouTube / YT Music app on the head unit with 2-way Play/Pause sync.
  - **Waze Route & Preview Sync:** Search/preview routes and start, overwrite, or cancel Waze navigation on your phone and mirror it directly onto the head unit's Waze app.
  - **Auto Phone Keyboard:** Opening an input field on the head unit focuses Astra Link's keyboard on your phone with instant typing and Enter-to-search.
  - **Calls & Notifications:** Answer/manage calls and notifications on the head unit over LAN/Wi-Fi or hotspot.
- **Quick Settings "Choose profile" Whitelist**
  - Custom `SystemUI` Quick Settings tile & modal (`headunit_extras/`) to whitelist a single connected phone or tap **+ Add new phone** to jump straight to Astra's QR pairing screen.
- **GitHub Auto-Updater**
  - Checks `https://github.com/dennyangelo/Astra/releases/latest`, prompts to update, installs via root shell (`pm install -r -d`), and cleans up temporary APK files automatically.

---

## Included Head-Unit Extras (`headunit_extras/`)

- `SystemUI_ChooseProfile.apk` & `overlay_systemui_rood.apk` — OLED-black top/bottom bar overlays + **Choose profile** Quick Settings tile.
- Build scripts for regenerating SystemUI overlays and themes.
