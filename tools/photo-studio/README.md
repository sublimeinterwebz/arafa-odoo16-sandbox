# Photo Studio

A small app that runs on your Mac and helps you make lifestyle photos of products with the Gemini app, review them, and add the ones you approve to the product pages in Odoo.

With a Gemini API key it makes the photos for you, at a small cost per photo. Without one, you copy the prompts into the Gemini app and use your normal subscription.

## Start

Double-click **Start Photo Studio.command**. A page opens in your browser. Keep the Terminal window open while you work.

The first time, it asks for your Odoo email. The API key is read from `Downloads/arafa-odoo-key.docx`, or you can paste it.

## Use

1. **Choose products.** Filter by category, tag, or "No extra photos yet", and tick the colours or designs you want. Then press *Photos of each* for a set of photos of every product, or *Combine in one photo* for one photo with 2 to 6 products together.
2. **Make and review.** With Gemini connected, press *Make 3 photos*, or *Make photos for N products* to do the whole list. The app shows the cost and asks first. Photos appear beside the original as they are finished, where you approve or reject them. *Make again* tries once more, and you can say what should change. To work by hand instead, press *Copy photo* and paste it in Gemini, then *Copy prompt* and paste it. Download the photos you like in Gemini. They appear beside the original, where you approve or reject them. The prompt asks for every shot in the set; pick one shot to make only that one.
3. **Upload.** Approved photos join the extra photos on the product page, in the order of the set. Tick *Make it the main photo*, or press *Set as main photo* later, to show one first. The old main photo moves to the extra photos, and you can put it back. You can also upload from the review step. A product leaves the list once its photos are in the store, and stays under *Upload*, where you can make another.

**Connecting Gemini.** Press *Connect Gemini* at the top and paste an API key from [Google AI Studio](https://aistudio.google.com/apikey). The key's project needs billing, which is separate from a Google AI Pro subscription. Set the most you want to spend each month; the app doesn't start photos that would go over it. The amounts are the app's own count, using Google's prices from 24 December 2026, so check Google AI Studio for the exact bill.

**Combined photos.** By hand, attach the product photos in the numbered order, or press *Show all photos in Finder* and drag them into Gemini together. After you approve the photo, find it under *Upload*: click each product in the photo to place its marker, then press *Copy the details* for the Shop The Look section. The app doesn't change the homepage. You can also add the photo to the pages of the products in it.

**Rooms and Shuffle.** Every product gets three photos: a plain *Main photo* that looks the same across the shop, a *Room view* and a *Close-up*. Choose the room, then press *Shuffle* for a new setting, light, way of showing the product, camera angle and close-up. Shuffle stays in the room, avoids what other products got lately, and keeps what you lock. Choosing something yourself locks it. *Shuffle all* does the whole list.

The settings for each room, the kinds of light and the angles for each product type are in the *Prompt templates* tab, one per line as `Name: description`. If you edited templates in an earlier version, your text is kept in `data/prompt-templates-old.json`. The first carpet style is kept in `carpet-style-original.txt`.

For a plain fabric, the app measures the average colour of the product photo and adds it to the prompt, because Gemini tends to make cool greys warmer.

After an update, double-click **Start Photo Studio** again. It replaces the copy that is still open.

## What it can change

It connects only to the `staging` database on staging.arafamall.com. Both are fixed in `odoo_client.py`. It can only change product photos: it adds the photos you approved, and replaces a main photo when you ask. It never deletes a photo or changes anything else about a product. A copy of every main photo it replaces is kept in `data/photos`.

Your work is kept in the `data` folder. If an uploaded photo is missing from the list, the app finds it in the store and adds it back when it starts. Your email, the Gemini key, and the Odoo key if you typed it, are kept in `~/.arafa-photo-studio`, never in this folder.

## For developers

Python 3.9+ standard library only. Run the tests with `python3 -m unittest discover tests`.

- `odoo_client.py`: every call to Odoo.
- `prompts.py`: product type, material, colour and size detection, and the default templates.
- `gemini.py`: the Gemini API, the queue of photos being made, and the spending limit.
- `store.py`: jobs, photos and the Downloads watcher.
- `app.py`: the local web server. `static/index.html`: the page.

`gemini.py` holds the models and prices at the top. Update them there when Google changes them. Photos from the API and photos downloaded by hand both go through `Store.add_result`.
