-- Spotify's covers with 300 pixels instead of 64. Only the start of the file name differs.
UPDATE songs SET cover_url = replace(cover_url, '/ab67616d00004851', '/ab67616d00001e02')
WHERE cover_url LIKE 'https://i.scdn.co/image/ab67616d00004851%';
