# Builds the look_*.xml views from the .scss and .js files. look_card.xml is written by hand.
import os; D = os.path.dirname(os.path.abspath(__file__)) + "/"
import sass,re
from lxml import etree
def css(f):
    c=sass.compile(filename=f,output_style='compact');c=re.sub(r'/\*.*?\*/','',c,flags=re.S).replace('@charset "UTF-8";','').replace('\ufeff','')
    c=re.sub(r'\n+','\n',c).replace(' > ',' ').strip(); assert not set('<>&')&set(c)
    return c
F='https://fonts.googleapis.com/css2?family=Playfair+Display:ital,wght@0,400..700;1,400..700&amp;family=Raleway:wght@400;500;600;700&amp;display=swap'
# In the head, so it counts for the very first thing the browser shows of a page: the page colour instead of white,
# and, when a photo is on its way (lgo.js), waiting for the page to be complete enough to receive it
pages=f'''<data inherit_id="website.layout">
<xpath expr="//head" position="inside">
<style t-ignore="true" type="text/css">
html {{ background-color: #FFF8F5; }}
@media (prefers-reduced-motion: no-preference) {{ @view-transition {{ navigation: auto; }} }}
</style>
<script t-ignore="true" type="text/javascript">
(function () {{
  try {{ if (!(sessionStorage.getItem('o_arafa_going') || sessionStorage.getItem('o_arafa_back'))) {{ return; }} }} catch (e) {{ return; }}
  var link = document.createElement('link');
  link.rel = 'expect';
  link.setAttribute('blocking', 'render');
  link.href = '#o_arafa_ready';
  document.head.appendChild(link);
}})();
</script>
</xpath>
<xpath expr="//div[@id='wrapwrap']" position="after"><span id="o_arafa_ready" hidden="hidden"/></xpath>
<xpath expr="//div[@id='wrapwrap']" position="before">
<t t-call="arafa_custom.look_base"/>
<style t-ignore="true" type="text/css">
{css(D+'lpages.scss')}
</style>
</xpath>
</data>'''
base=f'''<t t-name="arafa_custom.look_base">
<!-- The fonts load beside the page, so it never waits for them -->
<link t-ignore="true" rel="stylesheet" media="print" onload="this.media='all'" href="{F}"/>
<noscript t-ignore="true"><link rel="stylesheet" href="{F}"/></noscript>
<style t-ignore="true" type="text/css">
{css(D+'lbase.scss')}
</style>
<script t-ignore="true" type="text/javascript">
{open(D+'lsearch.js').read()}
</script>
<script t-ignore="true" type="text/javascript">
{open(D+'lgo.js').read()}
</script>
<script t-ignore="true" type="text/javascript">
{open(D+'lbase.js').read()}
</script>
<script t-ignore="true" type="text/javascript">
{open(D+'lmenu.js').read()}
</script>
</t>'''
prod=f'''<data inherit_id="website_sale.product">
<xpath expr="//section[@id='product_detail']" position="before">
<style t-ignore="true" type="text/css">
{css(D+'lprod.scss')}
</style>
<style t-ignore="true" t-if="product.sudo().uom_id.category_id == request.env.ref('uom.uom_categ_length').sudo()" type="text/css">
#wrapwrap #product_detail .product_price .oe_price::after {{ content: " / m"; font: 400 15px/22px Raleway, Arial, sans-serif; color: #50453E; }}
#wrapwrap .o_wsale_product_page #product_detail #o-carousel-product .o_carousel_product_outer {{ aspect-ratio: 3 / 2; }}
</style>
</xpath>
<xpath expr="//section[@id='product_detail']/*[1]" position="before">
<t t-set="_ar_categ" t-value="category or product.public_categ_ids.filtered(lambda c: not c.parent_id)[:1] or product.public_categ_ids[:1]"/>
<nav class="o_arafa_crumb" aria-label="Breadcrumb"><a href="/">Home</a> / <t t-if="_ar_categ"><a t-attf-href="/shop/category/#{{slug(_ar_categ)}}" t-esc="_ar_categ.name"/> / </t><span class="o_arafa_wname" t-esc="product_variant.x_website_name or product.name"/></nav>
</xpath>
<xpath expr="//a[@id='add_to_cart']/i" position="replace"/>
<xpath expr="//a[@id='add_to_cart']/span" position="replace"><span>Add to bag</span></xpath>
<xpath expr="//t[@t-set='additional_title']" position="attributes"><attribute name="t-value">product_variant.x_website_name or product.name</attribute></xpath>
<!-- The website name of the chosen variant, when it has one -->
<xpath expr="//h1[@itemprop='name']" position="attributes"><attribute name="t-if">not product_variant.x_website_name</attribute></xpath>
<xpath expr="//h1[@itemprop='name']" position="after"><h1 t-if="product_variant.x_website_name" itemprop="name" t-esc="product_variant.x_website_name"/>
<t t-set="_ar_wn" t-value="dict([(v.id, v.x_website_name) for v in product.product_variant_ids if v.x_website_name and not v.website_hidden])"/>
<i t-if="_ar_wn" class="d-none" id="o_arafa_names" t-att-data-names="json.dumps(_ar_wn)" t-att-data-name="product.name"/>
<!-- Another code with the same website name: its sizes are offered here too, each opens the page of its own variant -->
<t t-set="_ar_sep" t-value="product_variant.product_template_attribute_value_ids.filtered(lambda a: a.attribute_line_id.show_separately_on_ecom)"/>
<t t-if="_ar_sep and product_variant.x_website_name"><t t-set="_ar_same" t-value="product.product_variant_ids.filtered(lambda v: v.x_website_name == product_variant.x_website_name and not v.website_hidden)"/>
<!-- One name in several shades -->
<i t-if="len(set(_ar_same.mapped('x_website_shade'))) &gt; 1" class="d-none" id="o_arafa_shades" t-att-data-shade="product_variant.x_website_shade" t-att-data-variants="json.dumps([[v.x_website_shade or v.x_website_name, website.image_url(v, 'image_256'), v.website_url.replace('#', '?v=%s#' % v.id), v.product_template_attribute_value_ids.ids, 1 if v.allow_out_of_stock_order or v.type != 'product' or v.sudo().with_context(warehouse=website._get_warehouse_available()).free_qty &gt; 0 else 0] for v in _ar_same])"/>
<t t-set="_ar_same" t-value="_ar_same.filtered(lambda v: _ar_sep - v.product_template_attribute_value_ids and v.x_website_shade == product_variant.x_website_shade)"/>
<t t-foreach="_ar_same" t-as="_ar_v"><t t-set="_ar_size" t-value="_ar_v.product_template_attribute_value_ids.filtered(lambda a: 'size' in a.with_context(lang='en_US').attribute_id.name.lower())[:1]"/>
<a t-if="_ar_size" class="d-none o_arafa_same" t-att-href="_ar_v.website_url.replace('#', '?v=%s#' % _ar_v.id)" t-att-data-order="json.dumps(_ar_size.attribute_line_id.product_template_value_ids.ids)" t-att-data-value="_ar_size.id" t-esc="_ar_size.name"/></t></t></xpath>
<xpath expr="//h1[@itemprop='name']" position="before">
<p t-if="_ar_categ" class="o_arafa_label o_arafa_pcat"><a t-attf-href="/shop/category/#{{slug(_ar_categ)}}" t-esc="_ar_categ.name"/></p>
</xpath>
<xpath expr="//div[@id='o_product_terms_and_share']" position="after">
<!-- Accessory Products on the product form, up to three, one per product, in stock only -->
<t t-set="_acc" t-value="request.env['product.product'].search(website.sale_product_domain() + [('id', 'in', product.sudo().accessory_product_ids.ids), ('is_published', '=', True), ('website_hidden', '=', False), ('product_tmpl_id', '!=', product.id)])"/>
<t t-set="_acc" t-value="_acc.filtered(lambda v: v.allow_out_of_stock_order or v.type != 'product' or v.sudo().with_context(warehouse=website._get_warehouse_available()).free_qty &gt; 0)"/>
<t t-set="_acc" t-value="[(_acc &amp; t.product_variant_ids)[0] for t in _acc.product_tmpl_id][:3]"/>
<section t-if="_acc" class="o_arafa_fbt o_not_editable" aria-label="Frequently Bought Together">
<p class="o_arafa_label">Complete the Room</p><h2>Frequently Bought Together</h2>
<t t-foreach="_acc" t-as="_a"><t t-set="_info" t-value="_a._get_combination_info_variant()"/><t t-set="_auom" t-value="_a.sudo().uom_id"/><t t-set="_metre" t-value="_auom.category_id == request.env.ref('uom.uom_categ_length').sudo()"/>
<label><input type="checkbox" class="form-check-input" checked="checked" t-att-value="_a.id" t-att-data-price="_info['price']" t-att-aria-label="_a.x_website_name or _a.name"/><img t-att-src="website.image_url(_a, 'image_128')" alt="" loading="lazy"/>
<span style="min-width: 0"><a class="o_arafa_ellipsis" t-att-href="_a.website_url.replace('#', '?v=%s#' % _a.id)" t-esc="_a.x_website_name + (', ' + _a.x_website_shade if _a.x_website_shade else '') if _a.x_website_name else _a.name"/><small t-if="_metre or _a.product_template_attribute_value_ids" class="o_arafa_ellipsis" t-esc="' · '.join(_a.product_template_attribute_value_ids.filtered(lambda a: not _a.x_website_name or 'size' in a.with_context(lang='en_US').attribute_id.name.lower()).mapped('name') + (['1 ' + _auom.name] if _metre else []))"/></span>
<span class="o_arafa_fbt_price" t-esc="_info['price']" t-options="{{'widget': 'monetary', 'display_currency': website.currency_id}}"/></label></t>
<div class="o_arafa_fbt_sum"><span>Selected (<span class="o_arafa_fbt_count" t-esc="len(_acc)"/>)</span><b class="o_arafa_fbt_total" t-esc="0.0" t-options="{{'widget': 'monetary', 'display_currency': website.currency_id}}"/></div>
<button type="button" class="btn btn-outline-primary o_arafa_fbt_add">Add selected (<span class="o_arafa_fbt_n" t-esc="len(_acc)"/>) to bag</button></section>
</xpath>
<xpath expr="//section[@id='product_detail']" position="after">
<!-- Alternative Products on the product form, up to eight, in stock only -->
<t t-set="_alt" t-value="request.env['product.template'].search(website.sale_product_domain() + [('id', 'in', product.sudo().alternative_product_ids.ids), ('is_published', '=', True), ('id', '!=', product.id)], order='website_sequence, id')"/>
<t t-set="_alt_ok" t-value="_alt.product_variant_ids.filtered(lambda v: not v.website_hidden and (v.allow_out_of_stock_order or v.type != 'product' or v.sudo().with_context(warehouse=website._get_warehouse_available()).free_qty &gt; 0)).product_tmpl_id"/>
<t t-set="_alt" t-value="(_alt &amp; _alt_ok)[:8]"/>
<section t-if="_alt" class="o_arafa_similar o_not_editable"><div class="container"><h2 class="o_arafa_display">Similar Products</h2>
<t t-set="card_batch" t-value="_alt.ids"/><t t-set="card_variants" t-value="_alt.product_variant_ids.ids"/><div class="o_arafa_grid"><t t-foreach="_alt" t-as="_t"><t t-call="arafa_custom.look_card"><t t-set="card" t-value="_t"/></t></t></div></div></section>
<!-- Colour or design options named only by a code get a small photo -->
<t t-foreach="product.attribute_line_ids" t-as="_ar_line"><t t-set="_ar_name" t-value="_ar_line.with_context(lang='en_US').attribute_id.name.lower()"/>
<t t-set="_ar_photo" t-value="'design' in _ar_name and not _ar_line.show_separately_on_ecom"/>
<t t-if="_ar_line.attribute_id.display_type == 'radio' and ('color' in _ar_name or _ar_photo)">
<t t-foreach="_ar_line.product_template_value_ids" t-as="_ar_val"><t t-set="_ar_var" t-value="product.product_variant_ids.filtered(lambda v: _ar_val in v.product_template_attribute_value_ids and not v.website_hidden)"/>
<t t-if="_ar_photo"><t t-set="_ar_var" t-value="_ar_var.filtered(lambda v: v.image_variant_128) or _ar_var"/></t><t t-set="_ar_var" t-value="_ar_var[:1]"/>
<i t-if="_ar_var" class="d-none" t-att-data-ar-swatch="_ar_val.id" t-att-data-photo="'1' if _ar_photo else None" t-att-data-src="website.image_url(_ar_var, 'image_256' if _ar_photo else 'image_128') if _ar_var.with_context(bin_size=True).image_variant_128 else None"/></t>
<!-- Not every design comes in every size: what can be bought, for the script -->
<t t-if="_ar_photo"><t t-set="_ar_all" t-value="product.product_variant_ids.filtered(lambda v: not v.website_hidden and _ar_line in v.product_template_attribute_value_ids.attribute_line_id)"/>
<i class="d-none" id="o_arafa_designs" t-att-data-designs="json.dumps(_ar_line.product_template_value_ids.ids)" t-att-data-variants="json.dumps([[v.product_template_attribute_value_ids.ids, 1 if v.allow_out_of_stock_order or v.type != 'product' or v.sudo().with_context(warehouse=website._get_warehouse_available()).free_qty &gt; 0 else 0] for v in _ar_all])"/></t></t></t>
<script t-ignore="true" type="text/javascript">
{open(D+'lprod.js').read()}
</script>
</xpath>
</data>'''
shop=f'''<data inherit_id="website_sale.products">
<xpath expr="//div[hasclass('o_wsale_products_main_row')]" position="attributes"><attribute name="t-if">False</attribute></xpath>
<xpath expr="//div[hasclass('o_wsale_products_main_row')]" position="before">
<style t-ignore="true" type="text/css">
{css(D+'lshop.scss')}
</style>
<!-- The cards Odoo hands over know nothing of website names, and list all designs of a product in a row.
     Without filters the list is made again here: one card for each website name, names can be searched,
     and a product with more than 12 cards is spread among the others. -->
<t t-if="not any(request.params.get(k) for k in ('attrib', 'tags', 'min_price', 'max_price'))">
<t t-set="_term" t-value="(original_search or search or '').strip()"/>
<t t-set="_dom" t-value="website.sale_product_domain() + ([('public_categ_ids', 'child_of', category.id)] if category else [])"/>
<t t-set="_by" t-value="'is_published desc, %s, id desc' % (request.params.get('order') or website.shop_default_sort)"/>
<t t-set="_spread" t-value="not _term and not request.params.get('order')"/>
<t t-set="_found" t-value="request.env['product.template'].search(_dom, order=_by)"/><t t-set="_hits" t-value="request.env['product.product']"/>
<t t-if="_term">
<t t-set="_words" t-value="[('x_website_name', 'ilike', w) for w in _term.split()]"/>
<t t-set="_hit_dom" t-value="[('website_hidden', '=', False), ('x_website_name', '!=', False), ('product_tmpl_id', 'in', _found.ids)]"/>
<t t-foreach="_term.split()" t-as="_w"><t t-set="_done" t-value="_hit_dom.extend(['|', '|', ('x_website_name', 'ilike', _w), ('x_website_shade', 'ilike', _w), ('product_tmpl_id.public_categ_ids.name', 'ilike', _w)])"/></t>
<!-- Words found only in the category name are not a hit -->
<t t-set="_hits" t-value="request.env['product.product'].search(_hit_dom).filtered_domain(['|'] * (len(_words) - 1) + _words)"/>
<!-- A name found beats the similar word Odoo fell back to -->
<t t-if="_hits and original_search"><t t-set="original_search" t-value="False"/><t t-set="search" t-value="_term"/><t t-set="search_count" t-value="0"/></t>
<t t-set="_found" t-value="website._search_with_fuzzy('products_only', search, limit=None, order=_by, options={{'displayDescription': True, 'displayDetail': True, 'displayExtraDetail': True, 'displayExtraLink': True, 'displayImage': True, 'allowFuzzy': False, 'category': str(category.id) if category else None, 'min_price': 0.0, 'max_price': 0.0, 'attrib_values': [], 'display_currency': website.currency_id}})[1][0].get('results', _found) if search_count else _found[:0]"/>
</t>
<t t-set="_first" t-value="[]"/><t t-set="_rest" t-value="[]"/><t t-set="_big" t-value="[]"/>
<t t-foreach="request.env['product.template'].search([('id', 'in', (_found | _hits.product_tmpl_id).ids)], order=_by)" t-as="_t">
<t t-set="_cs" t-value="[]"/><t t-set="_seen" t-value="[]"/><t t-set="_hv" t-value="(_hits &amp; _t.product_variant_ids).product_template_attribute_value_ids.product_attribute_value_id"/>
<t t-foreach="_t.get_ecom_virtual_cards()" t-as="_c"><t t-set="_own" t-value="'?v=' in _c.website_url"/><t t-set="_wn" t-value="_c.variant.x_website_name if _own else False"/>
<t t-if="_wn not in _seen"><t t-set="_done" t-value="_wn and _seen.append(_wn)"/>
<t t-if="_hits &amp; _t.product_variant_ids and (not _own or _c.attribute_value in _hv or _wn in _hits.mapped('x_website_name'))"><t t-set="_done" t-value="_first.append(_c)"/></t>
<t t-elif="_t in _found"><t t-set="_done" t-value="_cs.append((not _wn, _c))"/></t></t></t>
<t t-set="_done" t-value="_big.append((len(_rest), sorted(_cs, key=lambda x: x[0]))) if _spread and len(_cs) &gt; 12 else _rest.extend([x[1] for x in _cs])"/></t>
<t t-set="_places" t-value="list(enumerate(_rest))"/>
<t t-foreach="_big" t-as="_b"><t t-set="_gap" t-value="(len(_rest) - _b[0]) / len(_b[1])"/><t t-set="_done" t-value="_places.extend([(_b[0] - 0.5 + n * _gap, x[1]) for n, x in enumerate(_b[1])])"/></t>
<!-- Matches by website name come first, then what Odoo found itself -->
<t t-set="_cards" t-value="_first + [x[1] for x in sorted(_places, key=lambda x: x[0])]"/>
<t t-set="search_count" t-value="len(_cards)"/>
<t t-set="pager" t-value="website.pager(url='/shop' + ('/category/' + slug(category) if category else ''), total=search_count, page=int(request.params.get('page') or 1), step=ppg, scope=7, url_args=dict([(k, v) for k, v in request.httprequest.args.items()]))"/>
<t t-set="search_product" t-value="_cards[pager['offset']:pager['offset'] + ppg]"/>
</t>
<t t-set="_tops" t-value="request.env['product.public.category'].search([('parent_id', '=', False)] + website.website_domain())"/>
<t t-set="_root" t-value="category.parents_and_self[:1] if category else False"/>
<!-- A category that is its parent's only sub-category goes by the parent's name -->
<t t-set="_named" t-value="category.parent_id if category and category.parent_id and len(category.parent_id.child_id) == 1 else category"/>
<t t-set="_title" t-value="_named.name if category else 'Search results' if search else 'All Collections'"/>
<div class="o_arafa_shop">
<nav class="o_arafa_crumb" aria-label="Breadcrumb"><a href="/">Home</a> / <t t-if="category"><a href="/shop">Shop</a> / <t t-foreach="_named.parents_and_self[:-1]" t-as="_p"><a t-attf-href="/shop/category/#{{slug(_p)}}" t-esc="_p.name"/> / </t></t><span t-esc="_title"/></nav>
<div class="o_arafa_shop_head"><h1 t-esc="_title"/><span><t t-esc="search_count"/> item<t t-if="search_count != 1">s</t></span></div>
<div class="o_arafa_shop_bar">
<nav class="o_arafa_chips" aria-label="Categories"><a class="o_arafa_chip o_arafa_label" href="/shop" t-att-aria-pressed="'false' if category else 'true'">All</a>
<a t-foreach="_tops" t-as="_c" class="o_arafa_chip o_arafa_label" t-attf-href="/shop/category/#{{slug(_c)}}" t-att-aria-pressed="'true' if _root and _c.id == _root.id else 'false'" t-esc="_c.name"/></nav>
<nav t-if="_root and len(_root.child_id) &gt; 1" class="o_arafa_chips o_arafa_subs" t-attf-aria-label="In #{{_root.name}}">
<a t-foreach="_root.child_id" t-as="_c" class="o_arafa_label" t-attf-href="/shop/category/#{{slug(_c)}}" t-att-aria-current="'page' if category.id == _c.id else None" t-esc="_c.name"/></nav>
<form class="o_arafa_shop_tools" method="get" t-attf-action="/shop#{{'/category/' + slug(category) if category else ''}}">
<input type="search" name="search" class="form-control" readonly="readonly" aria-haspopup="dialog" t-att-value="original_search or search or ''" placeholder="Search products" aria-label="Search"/>
<select name="order" class="form-select" aria-label="Sort products"><option t-foreach="website_sale_sortable" t-as="_s" t-att-value="_s[0]" t-att-selected="'selected' if _s[0] == request.params.get('order', '') else None" t-esc="_s[1]"/></select></form>
</div>
<p t-if="original_search and products" class="o_arafa_shop_note">No results for “<t t-esc="original_search"/>”. Showing results for “<t t-esc="search"/>”.</p>
<div t-if="category" class="o_arafa_shop_intro" id="category_header" data-editor-message="Drag building blocks here to customize the header of this category." t-field="category.website_description"/>
<t t-set="card_batch" t-value="list(set([c.id for c in search_product]))"/>
<t t-set="card_variants" t-value="request.env['product.template'].browse(card_batch).product_variant_ids.ids"/>
<div t-if="search_product" class="o_arafa_grid"><t t-foreach="search_product" t-as="_p"><t t-call="arafa_custom.look_card"><t t-set="card" t-value="_p"/></t></t></div>
<p t-else="" class="o_arafa_empty">Nothing found<t t-if="search"> for “<t t-esc="search"/>”</t>. <a href="/shop">See all collections</a></p>
<nav t-if="pager['page_count'] &gt; 1" class="o_arafa_pager" aria-label="Pages">
<t t-set="_page" t-value="pager['page']['num']"/><t t-set="_last" t-value="pager['page_count']"/>
<t t-set="_urls" t-value="dict([(p['num'], p['url']) for p in pager['pages']] + [(1, pager['page_first']['url']), (_last, pager['page_last']['url'])])"/>
<t t-set="_nums" t-value="sorted(set([1, _last] + list(range(max(1, _page - 1), min(_last, _page + 1) + 1)) + ([2, 3] if _page == 1 and _last &gt; 2 else []) + ([_last - 1, _last - 2] if _page == _last and _last &gt; 2 else [])))"/>
<p>Showing <t t-esc="pager['offset'] + 1"/> to <t t-esc="min(pager['offset'] + ppg, search_count)"/> of <t t-esc="search_count"/></p>
<div class="o_arafa_pager_line" aria-hidden="true"><i t-attf-style="width: #{{min(pager['offset'] + ppg, search_count) * 100 // search_count}}%"/></div>
<div class="o_arafa_pages">
<a t-att-class="'o_arafa_step' + (' o_off' if _page == 1 else '')" t-att-href="_urls.get(_page - 1)" t-att-data-page="_page - 1" t-att-aria-disabled="'true' if _page == 1 else None" aria-label="Previous page"><i class="fa fa-chevron-left"/></a>
<t t-foreach="_nums" t-as="_n"><span t-if="_n_index and _n - _nums[_n_index - 1] &gt; 1" class="o_arafa_gap">…</span><a class="o_arafa_num" t-att-href="_urls.get(_n)" t-att-data-page="_n" t-att-aria-current="'page' if _n == _page else None" t-attf-aria-label="Page #{{_n}}" t-esc="_n"/></t>
<a t-att-class="'o_arafa_step' + (' o_off' if _page == _last else '')" t-att-href="_urls.get(_page + 1)" t-att-data-page="_page + 1" t-att-aria-disabled="'true' if _page == _last else None" aria-label="Next page"><i class="fa fa-chevron-right"/></a>
</div></nav>
</div>
<script t-ignore="true" type="text/javascript">
{open(D+'lshop.js').read()}
</script>
</xpath>
</data>'''
# Cart, address, payment and confirmation: one shared style sheet and a small view per page
bag=f'''<t t-name="arafa_custom.look_bag">
<style t-ignore="true" type="text/css">
{css(D+'lbag.scss')}
</style>
</t>'''
def page(inherit,extra=''): return f'''<data inherit_id="{inherit}">
<xpath expr="//div[@id='wrap']" position="before"><t t-call="arafa_custom.look_bag"/></xpath>{extra}
</data>'''
# The customer's address: Odoo's own widget shows it empty on this database, so it is written out
# The website name of a variant plus its shade and size, as a QWeb expression. Without one, whatever Odoo shows.
def named(p,other): return f"""{p}.x_website_name + (', ' + {p}.x_website_shade if {p}.x_website_shade else '') + ''.join(' (%s)' % n for n in {p}.product_template_attribute_value_ids.filtered(lambda a: 'size' in a.with_context(lang='en_US').attribute_id.name.lower()).mapped('name')) if {p}.x_website_name else {other}"""
line_name=named('line.product_id','line.name_short')
adr=lambda p: f'''<t t-esc="', '.join(x.strip() for x in {p}.sudo().contact_address.splitlines() if x.strip())"/>'''
def fix(p): return f'''
<xpath expr="//span[@t-esc='{p}']" position="replace"><span class="address-inline">{adr(p)}</span></xpath>'''
onpay=f'''<data inherit_id="website_sale.address_on_payment">{fix('order.partner_id')}{fix('order.partner_shipping_id')}
</data>'''
kanban=f'''<data inherit_id="website_sale.address_kanban">
<xpath expr="//t[@t-esc='contact']" position="replace"><b t-esc="contact.sudo().name"/><div>{adr('contact')}</div></xpath>
</data>'''
cart=page('website_sale.cart','''
<xpath expr="//div[hasclass('oe_website_sale')]/div[1]" position="before">
<div class="o_arafa_bag_head"><h1>Your Bag</h1><a href="/shop">Continue Shopping</a></div>
</xpath>
<xpath expr="//div[@id='wrap']" position="after">
<script t-ignore="true" type="text/javascript">
'''+open(D+'lbag.js').read()+'''
</script>
</xpath>''')
lines='''<data inherit_id="website_sale.cart_lines">
<xpath expr="//table[@id='cart_products']//td[hasclass('td-img')]//span[@t-field]" position="attributes"><attribute name="t-field">line.product_id.image_512</attribute></xpath>
<!-- The website name, when the variant has one -->
<xpath expr="//table[@id='cart_products']//strong[@t-field='line.name_short']" position="attributes"><attribute name="t-field"/><attribute name="t-esc">'''+line_name+'''</attribute></xpath>
<xpath expr="//table[@id='suggested_products']//strong[@t-esc]" position="attributes"><attribute name="t-esc">'''+named('product',"combination_info['display_name']")+'''</attribute></xpath>
<!-- Odoo shows the price of one piece here. The bag shows what the whole line costs, from Odoo's own line totals.
     data-each lets the bag script show a new quantity before the shop has answered. -->
<xpath expr="//table[@id='cart_products']//td[hasclass('td-price')]/t[@groups][1]" position="before">
<t t-set="_sum" t-value="line.price_total if request.env.user.has_group('account.group_show_line_subtotals_tax_included') else line.price_subtotal"/>
<t t-set="_old" t-value="line.price_unit * ((line.tq if 'tq' in line._fields else 0) or line.product_uom_qty)"/>
<t t-set="_step" t-value="line.product_uom_qty or 1"/>
<t t-set="_each" t-value="_old / _step * (1 - (line.discount or 0) / 100) * (_sum / line.price_subtotal if line.price_subtotal else 1)"/>
<span class="o_arafa_sum_now" t-att-data-each="repr(_each)" t-att-data-reward="'1' if line.is_reward_line else None" t-esc="_sum" t-options="{'widget': 'monetary', 'display_currency': website_sale_order.currency_id}"/>
<del t-if="line.discount &gt; 0 and not line.is_reward_line" class="o_arafa_sum_old" t-att-data-each="repr(_old / _step)" t-esc="_old" t-options="{'widget': 'monetary', 'display_currency': website_sale_order.currency_id}"/>
</xpath>
<xpath expr="//table[@id='cart_products']//td[hasclass('td-price')]/t[@groups='account.group_show_line_subtotals_tax_excluded']" position="replace"/>
<xpath expr="//table[@id='cart_products']//td[hasclass('td-price')]/t[@groups='account.group_show_line_subtotals_tax_included']" position="replace"/>
<xpath expr="//table[@id='cart_products']//td[hasclass('td-price')]/t[@t-if='line.discount']" position="replace"/>
<!-- Fabric: the number in the box is metres -->
<xpath expr="//table[@id='cart_products']//td[hasclass('td-product_name')]/div[1]" position="after"><div t-if="line.product_uom.category_id == request.env.ref('uom.uom_categ_length').sudo()" class="o_arafa_unit">Sold by the metre</div></xpath>
<!-- Empty bag: a way back to the shop. It sits inside the message, so Odoo removes both together -->
<xpath expr="//div[hasclass('js_cart_lines')][hasclass('alert-info')]" position="inside"><div class="mt-4"><a href="/shop" class="btn btn-primary">Back to the Shop</a></div></xpath>
</data>'''
# The client's view multiplies the discount by the number of pieces twice, so subtotal and discount were too high from 2 pieces up
total='''<data inherit_id="website_sale.total">
<xpath expr="//t[contains(@t-elif, 'l.discount')]/t[@t-set='total_discount_amount']" position="attributes"><attribute name="t-value">total_discount_amount + l.price_unit * (l.tq or l.product_uom_qty) * l.discount / 100.0</attribute></xpath>
</data>'''
def short(inherit): return f'''<data inherit_id="{inherit}">
<xpath expr="//*[@t-field='line.name_short' or @t-esc='line.name_short']" position="attributes"><attribute name="t-field"/><attribute name="t-esc">{line_name}</attribute></xpath>
</data>'''
# The customer's own order page: the website name, linked to that very design. Invoices keep the system name.
orders=f'''<data inherit_id="sale.sale_order_portal_content">
<xpath expr="//td[@id='product_name']/a" position="before"><t t-set="_ar_n" t-value="{named('line.product_id',"''")}"/>
<a t-if="_ar_n and line.product_id.website_published" t-att-href="line.product_id.website_url.replace('#', '?v=%s#' % line.product_id.id)" class="d-block text-wrap" style="max-width: 35vw" t-esc="_ar_n"/><span t-elif="_ar_n" class="d-block text-wrap" style="max-width: 35vw" t-esc="_ar_n"/></xpath>
<xpath expr="//td[@id='product_name']/a[@t-if='line.product_id.website_published']" position="attributes"><attribute name="t-if">not _ar_n and line.product_id.website_published</attribute></xpath>
<xpath expr="//td[@id='product_name']/t[@t-if='not line.product_id.website_published']" position="attributes"><attribute name="t-if">not _ar_n and not line.product_id.website_published</attribute></xpath>
</data>'''
# Pasted by hand into the "Sales: Order Confirmation" email template, in place of line.product_id.name
open(D+'mail_line_name.txt','w').write(named('line.product_id',"(line.product_id.name or '')")+'\n')
card=open(D+'look_card.xml').read()
for n,x in(('look_base',base),('look_site',pages),('look_card',card),('look_product',prod),('look_shop',shop),('look_bag',bag),('look_cart',cart),('look_cart_lines',lines),('look_total',total),('look_orders',orders),('look_summary',short('website_sale.cart_summary')),('look_popover',short('website_sale.cart_popover')),('look_checkout',page('website_sale.checkout')),('look_address',page('website_sale.address')),('look_payment',page('website_sale.payment')),('look_confirmation',page('website_sale.confirmation',fix('order.partner_invoice_id')+fix('order.partner_shipping_id'))),('look_address_on_payment',onpay),('look_address_kanban',kanban)): etree.fromstring(x);assert n!='look_cart' or not re.search('[<>&]',open(D+'lbag.js').read());open(D+n+'.xml','w').write(x);print(n,len(x))
