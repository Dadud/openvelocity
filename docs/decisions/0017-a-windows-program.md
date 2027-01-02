# Decision 0017: the app is a Windows program with its own window

Date: 2027-01-01 · Status: **asked for by the owner** on 2027-01-01 ("Work on polish. I want an exe not a web app").

## What changes

People start `OpenVelocity.exe`. It has its own window and icon. There is no browser, no command window, no local server and no open port, and Python
doesn't have to be installed. For an install the same program runs a second time as administrator, without a window, and the
first one shows how far it is.

| Part | What it is |
|---|---|
| `OpenVelocity.exe` | Our small starter (`tools/desktop/launcher.c`). It loads the Python in the folder `app` and nothing else |
| `app` | Python 3.13 from its maker's NuGet package, our code, and the window library |
| The window | [pywebview](https://pywebview.flowrl.com) 6.2.1 with WebView2, the part of Windows 11 that draws pages in programs |
| The pages | The ones we had, now held by the program. They ask it directly (`desktop.Bridge`) |

To be exact about "not a web app": the look is still written in HTML, as in many Windows programs, but nothing of it runs in a browser or goes over a network.

## Why this way

- **Rewriting the pages in a classic toolkit** (Tkinter, in Python itself) needs no library. It would mean a second version of every page, and would look older.
- **PyInstaller** makes the same kind of program, but only on Windows, and its starter is often taken for malware.
- **Seven small libraries come with pywebview.** The standard library can't open such a window. Versions and SHA-256 are pinned in `tools/build_app.py`, which
  builds on Linux and Windows. Their licenses are in `app/licenses`. The command line and the tests need none of them.

## What stays as it was

Decisions [0012](0012-first-install.md) and [0016](0016-test-release-and-the-app.md) hold. `real_link.py` is still the only file that can write.

| Rule | How it is kept |
|---|---|
| A person starts a write | A button under the warning, with Cancel preselected. Then Windows asks for permission ([decision 0016](0016-test-release-and-the-app.md#updates-from-the-app)) |
| No web page can press the button | The window has no address |
| No closing halfway | The window can't be closed while it writes. If it is killed, the helper goes on, and the app finds it again |
| The pages can ask for four things only | `tests/test_desktop.py` counts them, because the library offers every public name |

## Known limits

The program isn't signed, so Windows may warn at the first start. That needs a certificate, which costs money. Windows 10 may lack WebView2; the program then says where to get it.
