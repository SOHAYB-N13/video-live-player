LiveStreamer 1.0.0 - Windows desktop live stream player
========================================================

WHAT THIS IS
------------

LiveStreamer is a desktop media player for live and on-demand network streams, built on
libVLC. This package contains everything it needs: the application, its interface toolkit,
its Python runtime and its own complete copy of libVLC.

    LiveStreamer-Setup.exe      the installer (recommended)
    LiveStreamer-Portable.zip   the same application, to run without installing


REQUIREMENTS
------------

    Windows 10 (64-bit)  or  Windows 11 (64-bit)
    A Direct3D-capable graphics adapter

Nothing else. In particular you do NOT need:

    * Python, pip or any Python runtime
    * VLC media player, or any other media player
    * .NET, Java, or the Microsoft Visual C++ redistributable
    * Administrator rights to RUN the application

All required components are included in the package.


INSTALLING
----------

Run LiveStreamer-Setup.exe and follow the wizard.

The installer:
    * installs to  C:\Program Files\LiveStreamer
    * adds LiveStreamer to the Start Menu
    * offers a desktop shortcut
    * registers a normal Windows uninstaller (Settings > Apps > Installed apps)
    * installing a newer version over an existing one keeps your settings, playback
      history and resume positions

Administrator rights are required to install into Program Files, exactly as for any other
Windows application. If you would rather not use them, the wizard offers a per-user
installation; the application behaves identically either way.


PORTABLE VERSION
----------------

Extract LiveStreamer-Portable.zip anywhere and run LiveStreamer.exe. Nothing is written to
the installation folder, so it works from a USB stick.

A portable copy still keeps its settings, playback history and logs in the standard
per-user location, %APPDATA%\LiveStreamer. To keep them beside the extracted folder
instead - for a truly self-contained stick - create a file named

    LiveStreamer.portable

next to LiveStreamer.exe before the first run.


WHERE YOUR DATA LIVES
---------------------

    %APPDATA%\LiveStreamer\
        settings.json       your preferences
        livestreamer.db     playback history and resume positions
        logs\               application logs (livestreamer.log, crash.log)
        cache\              subtitle cache
        subtitles\          subtitles loaded from disk

Nothing is ever written into the installation directory, so the application runs without
administrator rights. Uninstalling keeps this folder by default; the uninstaller asks
before removing it.


TROUBLESHOOTING
---------------

The application will not start, or shows an error about the playback engine
    The package is incomplete. Reinstall it. If you are using the portable build, make sure
    the whole folder was extracted - in particular the "_internal" folder, which holds the
    media engine.

Video plays but there is no sound
    Check the volume control in the control bar and press M to unmute. If the source has a
    track your system cannot decode, the audio output shows nothing in the audio track menu.

Subtitles do not appear
    Press V to toggle them, or open the subtitle menu in the control bar to pick a track.
    Some files have no subtitle track at all.

Playback stalls or stops on a long stream
    The player re-fetches a stalled connection on its own and resumes where you were. If it
    gives up, press Reload. Persistent stalls are almost always the source server.

Something else went wrong
    Send %APPDATA%\LiveStreamer\logs\livestreamer.log, and crash.log if it exists. Both are
    plain text and contain no personal information beyond the URLs you have played.


UNINSTALLING
------------

Settings > Apps > Installed apps > LiveStreamer > Uninstall, or
Start Menu > LiveStreamer > Uninstall LiveStreamer.

The uninstaller removes the application and asks separately whether to remove your settings
and playback history. If you say no - or if the uninstall runs unattended - your data is
left in %APPDATA%\LiveStreamer.


WHAT IS IN THE PACKAGE
----------------------

    LiveStreamer.exe        the application
    _internal\              the application's private runtime
        Python 3.12 runtime
        Qt 6 (PySide6) interface toolkit and plugins
        the LiveStreamer Python package
        vlc\                libVLC 3.0.23 and its complete plugin set
            libvlc.dll, libvlccore.dll
            plugins\        363 modules: network access, TLS, demuxers, decoders,
                            audio/video output, subtitle decoders and the subtitle renderer
            lua\            playlist and metadata scripts

The bundled libVLC is used in preference to any VLC installed on the machine, so the
playback behaviour of this release does not depend on what happens to be installed.


LICENCE
-------

This program is free software; you can redistribute it and/or modify it under the terms of
the GNU General Public License as published by the Free Software Foundation; either version
2 of the License, or (at your option) any later version.

libVLC is (c) the VideoLAN project and is distributed under the GNU General Public License
version 2 or later. See https://www.videolan.org/legal.html.

Qt 6 is (c) The Qt Company and is used under the GNU Lesser General Public License version 3.
See https://www.qt.io/licensing.
