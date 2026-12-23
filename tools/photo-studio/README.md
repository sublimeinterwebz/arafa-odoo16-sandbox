# Photo Studio

A small app that runs on your Mac and helps you make lifestyle photos of products with the Gemini app, review them, and add the ones you approve to the product pages in Odoo.

It uses your normal Gemini subscription, so there is no cost per image.

## Start

Double-click **Start Photo Studio.command**. A page opens in your browser. Keep the Terminal window open while you work.

The first time, it asks for your Odoo email. The API key is read from `Downloads/arafa-odoo-key.docx`, or you can paste it.

## Use

1. **Choose products.** Filter by category, tag, or "No extra photos yet", and tick the colours or designs you want.
2. **Make and review.** Press *Copy photo* and paste it in Gemini, then *Copy prompt* and paste it. Download the photo you like in Gemini. It appears beside the original, where you approve or reject it.
3. **Upload.** Approved photos join the extra photos on the product page. Tick *Make it the main photo*, or press *Set as main photo* later, to show one first. The old main photo moves to the extra photos, and you can put it back. You can also upload from the review step. A product leaves the list once its photos are in the store, and stays under *Upload*, where you can make another.

Prompts come from a template for each product type, which you can edit in the *Prompt templates* tab.

## What it can change

It connects only to the `staging` database on staging.arafamall.com. Both are fixed in `odoo_client.py`. It can only change product photos: it adds the photos you approved, and replaces a main photo when you ask. It never deletes a photo or changes anything else about a product. A copy of every main photo it replaces is kept in `data/photos`.

Your work is kept in the `data` folder. If an uploaded photo is missing from the list, the app finds it in the store and adds it back when it starts. Your email, and the key if you typed it, are kept in `~/.arafa-photo-studio`, never in this folder.

## For developers

Python 3.9+ standard library only. Run the tests with `python3 -m unittest discover tests`.

- `odoo_client.py`: every call to Odoo.
- `prompts.py`: product type, material, colour and size detection, and the default templates.
- `store.py`: jobs, photos and the Downloads watcher.
- `app.py`: the local web server. `static/index.html`: the page.

To generate with the Gemini API later, send `job["prompt"]` and the job's source photo to the API and pass the returned bytes to `Store.add_result`. Review and upload stay the same.
