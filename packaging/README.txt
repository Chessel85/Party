PARTY
A simulation of a party where the guests like and dislike each other.

FIRST: right-click the zip file, choose "Extract All", and open the extracted folder.
Party will not work properly from inside the zip.

TO WATCH A PARTY
Double-click "Run party.bat". Press Esc to end it. A report of what happened then
opens in Notepad.

WITHOUT WATCHING (for example with a screen reader)
Double-click "Run without screen.bat". It runs two minutes of party in a few seconds
and opens the report in Notepad.

IF WINDOWS SAYS "Windows protected your PC"
Choose "More info", then "Run anyway". This appears because the app is not signed.

YOUR OWN PARTY
Copy sample_config.toml, edit the copy in Notepad, then drag it onto one of the two
.bat files.

WHERE THINGS GO
Reports are in the "reports" folder and event logs are in the "logs" folder.

Needs 64-bit Windows. Source code: https://github.com/Chessel85/Party
Party is MIT licensed (see LICENSE.txt). It includes Python (PSF licence) and
pygame-ce (LGPL, source at https://github.com/pygame-community/pygame-ce).
