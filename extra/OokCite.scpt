on open location this_URL
	set x to the offset of ":" in this_URL
	set y to the offset of "?" in this_URL
	--Extract any arguments
	set the arguments to text from (y + 1) to -1 of this_URL
	--Extract citekey
	set the citekey to text from (x + 1) to (y - 1) of this_URL
	--Compose url
	if (y is 0) then
		set citeURL to "http://localhost:8888/citekey/" & citekey
	else
		set citeURL to "http://localhost:8888/citekey/" & citekey & "&" & arguments

	end if

	tell application "Google Chrome"
		activate
		if (count every window) = 0 then
			make new window
		end if

		set ActivePage to window 1
		set Tab1 to make new tab at end of tabs of ActivePage
		set URL of Tab1 to citeURL
	end tell
end open location
