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
{open(D+'lfit.js').read()}
</script>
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
# The results page matches words the way the search panel does (lsearch.js): same plurals, same other words for things.
def words(text): return f"""[w[:-3] + 'y' if len(w) &gt; 5 and w.endswith('ies') else w[:-2] if w.endswith(('ches', 'shes', 'sses', 'xes')) else w[:-1] if len(w) &gt; 3 and w.endswith('s') and not w.endswith('ss') else w for w in ''.join([x if x.isalnum() else ' ' for x in ({text}).lower()]).split()]"""
also=dict(re.findall(r"(\w+): '([^']+)'",re.search(r'var ALSO = \{(.*?)\};',open(D+'lsearch.js').read(),re.S)[1]))
shop=f'''<data inherit_id="website_sale.products">
<xpath expr="//div[hasclass('o_wsale_products_main_row')]" position="attributes"><attribute name="t-if">False</attribute></xpath>
<xpath expr="//div[hasclass('o_wsale_products_main_row')]" position="before">
<style t-ignore="true" type="text/css">
{css(D+'lshop.scss')}
</style>
<!-- The cards Odoo hands over know nothing of website names, and list all designs of a product in a row.
     Without filters the list is made again here: one card for each website name, names can be searched,
     and a product with more than 12 cards is spread among the others. -->
<t t-set="_tops" t-value="request.env['product.public.category'].search([('parent_id', '=', False)] + website.website_domain())"/>
<!-- A collection is a top category. Its page keeps its name, and its sub-categories are the pills. -->
<t t-set="_root" t-value="category.parents_and_self[:1] if category else False"/>
<t t-if="not any(request.params.get(k) for k in ('attrib', 'tags', 'min_price', 'max_price'))">
<t t-set="_term" t-value="(original_search or search or '').strip()"/>
<t t-set="_dom" t-value="website.sale_product_domain() + ([('public_categ_ids', 'child_of', category.id)] if category else [])"/>
<t t-set="_by" t-value="'is_published desc, %s, id desc' % (request.params.get('order') or website.shop_default_sort)"/>
<t t-set="_spread" t-value="not _term and not request.params.get('order')"/>
<t t-set="_found" t-value="request.env['product.template'].search(_dom, order=_by)"/>
<t t-set="_rest" t-value="[]"/><t t-set="_big" t-value="[]"/>
<t t-foreach="_found" t-as="_t"><t t-set="_cs" t-value="[]"/><t t-set="_seen" t-value="[]"/>
<t t-foreach="_t.get_ecom_virtual_cards()" t-as="_c"><t t-set="_wn" t-value="_c.variant.x_website_name if '?v=' in _c.website_url else False"/>
<t t-if="_wn not in _seen"><t t-set="_done" t-value="_wn and _seen.append(_wn)"/><t t-set="_done" t-value="_cs.append((not _wn, _c))"/></t></t>
<t t-set="_done" t-value="_big.append((len(_rest), sorted(_cs, key=lambda x: x[0]))) if _spread and len(_cs) &gt; 12 else _rest.extend([x[1] for x in _cs])"/></t>
<t t-set="_places" t-value="list(enumerate(_rest))"/>
<t t-foreach="_big" t-as="_b"><t t-set="_gap" t-value="(len(_rest) - _b[0]) / len(_b[1])"/><t t-set="_done" t-value="_places.extend([(_b[0] - 0.5 + n * _gap, x[1]) for n, x in enumerate(_b[1])])"/></t>
<t t-set="_cards" t-value="[x[1] for x in sorted(_places, key=lambda x: x[0])]"/>
<!-- Odoo sorts by its own store price. Customers see the website price of each card, so that one counts here. -->
<t t-if="(request.params.get('order') or '').startswith('list_price')"><t t-set="_cards" t-value="sorted(_cards, key=lambda c: c._get_ecom_card_price() * (1.0 - (c.ecommerce_discount or 0.0) / 100.0), reverse=request.params['order'].endswith('desc'))"/></t>
<!-- Filters: material (x_filter_material, product form) and colour (x_filter_colour, x_filter_colour_2, variant form).
     The panel offers what the whole collection has. What would find nothing with the other choice is greyed out. -->
<t t-set="_mats" t-value="[k for k in (request.params.get('material') or '').split(',') if k]"/>
<t t-set="_cols" t-value="[k for k in (request.params.get('colour') or '').split(',') if k]"/>
<t t-set="_range" t-value="request.env['product.template'].search(website.sale_product_domain() + ([('public_categ_ids', 'child_of', _root.id)] if _root else []))"/>
<t t-set="_live" t-value="_range.product_variant_ids.filtered(lambda v: not v.website_hidden)"/>
<t t-set="_stocked" t-value="_live.filtered(lambda v: v.allow_out_of_stock_order or v.type != 'product') | _live.sudo().with_context(warehouse=website._get_warehouse_available()).filtered(lambda v: v.free_qty &gt; 0).sudo(False).with_context(warehouse=None)"/>
<t t-set="_has_mat" t-value="set(_range.mapped('x_filter_material'))"/><t t-set="_has_col" t-value="set(_live.mapped('x_filter_colour') + _live.mapped('x_filter_colour_2'))"/>
<t t-set="_facts" t-value="[]"/><t t-set="_hits" t-value="[]"/>
<!-- A search: every word must be found, or one of the other words for it -->
<t t-set="_also" t-value="{also}"/><t t-set="_ask" t-value="[[[w]] + ([_also[w].split()] if w in _also else []) for w in {words('_term')}]"/>
<t t-foreach="_cards" t-as="_c"><t t-set="_tv" t-value="request.env['product.template'].browse(_c.id).product_variant_ids &amp; _live"/>
<t t-if="'?v=' in _c.website_url"><t t-set="_v0" t-value="_c.variant"/><t t-set="_sep" t-value="_v0.product_template_attribute_value_ids.filtered(lambda a: a.attribute_line_id.show_separately_on_ecom)"/>
<t t-set="_tv" t-value="_tv.filtered(lambda v: not (_sep - v.product_template_attribute_value_ids) or (_v0.x_website_name and v.x_website_name == _v0.x_website_name))"/></t>
<t t-if="_ask"><t t-set="_tn" t-value="request.env['product.template'].browse(_c.id)"/><t t-set="_vn" t-value="_c.variant.x_website_name if '?v=' in _c.website_url else False"/>
<t t-set="_text" t-value="_vn or _c.name"/><t t-set="_w1" t-value="' %s ' % ' '.join({words('_text')})"/>
<t t-set="_text" t-value="' '.join([_tn.name] + _tv.product_template_attribute_value_ids.mapped('name'))"/><t t-set="_w2" t-value="' %s ' % ' '.join({words('_text')})"/>
<t t-set="_text" t-value="' '.join(_tn.public_categ_ids.parents_and_self.mapped('name'))"/><t t-set="_w3" t-value="' %s ' % ' '.join({words('_text')})"/>
<!-- 12 a word of the name, 10 the start of one, 5 the system name or an option, 3 the category -->
<t t-set="_pts" t-value="[]"/>
<t t-foreach="_ask" t-as="_ways"><t t-set="_best" t-value="0"/>
<t t-foreach="_ways" t-as="_one"><t t-set="_best" t-value="max(_best, min([max(12 * (' %s ' % w in _w1), 10 * (' ' + w in _w1), 5 * (' ' + w in _w2), 3 * (' ' + w in _w3)) for w in _one]))"/></t>
<t t-set="_done" t-value="_pts.append(_best)"/></t>
<t t-if="all(_pts)"><t t-set="_done" t-value="_hits.append((0 if _tv &amp; _stocked else 1, -sum(_pts), len(_facts)))"/></t></t>
<!-- Only colours that can be bought count, unless the whole card is sold out -->
<t t-set="_tv" t-value="(_tv &amp; _stocked) or _tv"/>
<t t-set="_done" t-value="_facts.append((_c, request.env['product.template'].browse(_c.id).x_filter_material, set(_tv.mapped('x_filter_colour') + _tv.mapped('x_filter_colour_2'))))"/></t>
<!-- Without a hit: what Odoo itself finds, also in descriptions and with a letter wrong -->
<t t-if="_hits"><t t-set="_facts" t-value="[_facts[h[2]] for h in (_hits if request.params.get('order') else sorted(_hits))]"/>
<t t-set="original_search" t-value="False"/><t t-set="search" t-value="_term"/></t>
<t t-elif="_term"><t t-set="_near" t-value="website._search_with_fuzzy('products_only', search, limit=None, order=_by, options={{'displayDescription': True, 'displayDetail': True, 'displayExtraDetail': True, 'displayExtraLink': True, 'displayImage': True, 'allowFuzzy': False, 'category': str(category.id) if category else None, 'min_price': 0.0, 'max_price': 0.0, 'attrib_values': [], 'display_currency': website.currency_id}})[1][0].get('results', _found) if search_count else _found[:0]"/>
<t t-set="_facts" t-value="[f for f in _facts if f[0].id in _near.ids]"/></t>
<t t-set="_can_mat" t-value="set([f[1] for f in _facts if not _cols or f[2].intersection(_cols)])"/>
<t t-set="_can_col" t-value="set([k for f in _facts if not _mats or f[1] in _mats for k in f[2]])"/>
<t t-set="_cards" t-value="[f[0] for f in _facts if (not _mats or f[1] in _mats) and (not _cols or f[2].intersection(_cols))]"/>
<t t-set="card_colours" t-value="_cols"/>
<t t-set="_groups" t-value="[('material', 'Material', [(o[0], o[1], o[0] in _mats, o[0] in _can_mat) for o in request.env['product.template'].fields_get(['x_filter_material'])['x_filter_material']['selection'] if o[0] in _has_mat or o[0] in _mats]),
('colour', 'Color Palette', [(o[0], o[1], o[0] in _cols, o[0] in _can_col) for o in request.env['product.product'].fields_get(['x_filter_colour'])['x_filter_colour']['selection'] if o[0] in _has_col or o[0] in _cols])]"/>
<t t-set="search_count" t-value="len(_cards)"/>
<t t-set="pager" t-value="website.pager(url='/shop' + ('/category/' + slug(category) if category else ''), total=search_count, page=int(request.params.get('page') or 1), step=ppg, scope=7, url_args=dict([(k, v) for k, v in request.httprequest.args.items()]))"/>
<t t-set="search_product" t-value="_cards[pager['offset']:pager['offset'] + ppg]"/>
</t>
<t t-set="_title" t-value="_root.name if _root else 'Search results' if search else 'All Collections'"/>
<!-- The pills: the sub-categories of a collection that hold products, or the collections themselves on /shop -->
<t t-set="_subs" t-value="_root.child_id.filtered(lambda c: request.env['product.template'].search_count(website.sale_product_domain() + [('public_categ_ids', 'child_of', c.id)])) if _root else _tops"/>
<t t-set="_keep" t-value="'?' + keep_query('material', 'colour', 'order') if _root and any(request.params.get(k) for k in ('material', 'colour', 'order')) else ''"/>
<t t-set="_sorts" t-value="[s for s in website_sale_sortable if not s[0].startswith('name ')]"/><t t-set="_order" t-value="request.params.get('order') or website.shop_default_sort"/>
<t t-set="_nf" t-value="len(_mats or []) + len(_cols or [])"/>
<div class="o_arafa_shop" t-att-data-collection="str(_root.id) if _root else '0'" t-attf-data-url="/shop#{{'/category/' + slug(category) if category else ''}}">
<div class="o_arafa_shop_head"><h1 t-esc="_title"/><span aria-live="polite"><t t-esc="search_count"/> item<t t-if="search_count != 1">s</t></span></div>
<div class="o_arafa_shop_bar">
<nav t-if="not _root or len(_subs) &gt; 1" class="o_arafa_chips" t-attf-aria-label="#{{'In ' + _root.name if _root else 'Collections'}}"><a class="o_arafa_chip o_arafa_label" t-attf-href="/shop#{{'/category/' + slug(_root) if _root else ''}}#{{_keep}}" t-att-aria-pressed="'true' if not category or category == _root else 'false'">All</a>
<a t-foreach="_subs" t-as="_c" class="o_arafa_chip o_arafa_label" t-attf-href="/shop/category/#{{slug(_c)}}#{{_keep}}" t-att-aria-pressed="'true' if _root and category == _c else 'false'" t-esc="_c.name.replace('Carpets', '').strip() if _root else _c.name"/></nav>
<!-- o_no_wait_lazy_js: these work before Odoo has loaded its own scripts -->
<div class="o_arafa_shop_tools">
<button type="button" class="o_no_wait_lazy_js o_arafa_tool" id="o_arafa_filters" aria-expanded="false" aria-controls="o_arafa_panel"><svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor" aria-hidden="true"><path d="M3 17v2h6v-2H3zM3 5v2h10V5H3zm10 16v-2h8v-2h-8v-2h-2v6h2zM7 9v2H3v2h4v2h2V9H7zm14 4v-2H11v2h10zm-6-4h2V7h4V5h-4V3h-2v6z"/></svg><span>Filters<b t-esc="' (%s)' % _nf if _nf else ''"/></span><i class="o_arafa_down" aria-hidden="true"/></button>
<div class="o_arafa_sort"><button type="button" class="o_no_wait_lazy_js o_arafa_tool" id="o_arafa_sort" aria-haspopup="listbox" aria-expanded="false" aria-controls="o_arafa_sorts"><span><span class="visually-hidden">Sort by: </span><t t-esc="([s[1] for s in _sorts if s[0] == _order] or [_sorts[0][1]])[0]"/></span><i class="o_arafa_down" aria-hidden="true"/></button>
<ul id="o_arafa_sorts" role="listbox" aria-label="Sort products" tabindex="-1" hidden="hidden"><li t-foreach="_sorts" t-as="_s" role="option" tabindex="-1" t-att-data-value="_s[0] if _s[0] != website.shop_default_sort else ''" t-att-aria-selected="'true' if _s[0] == _order else 'false'" t-esc="_s[1]"/></ul></div>
</div>
<div id="o_arafa_panel" class="o_arafa_panel" hidden="hidden" role="group" aria-label="Filters">
<t t-foreach="_groups or []" t-as="_g"><section t-if="_g[2]" t-att-data-group="_g[0]">
<h2><button type="button" class="o_no_wait_lazy_js o_arafa_fold" aria-expanded="true" t-attf-aria-controls="o_arafa_f_#{{_g[0]}}"><span t-esc="_g[1]"/><i class="o_arafa_down" aria-hidden="true"/></button></h2>
<t t-set="_tone" t-value="_g[0] == 'colour'"/><t t-set="_look" t-value="'o_no_wait_lazy_js ' + ('o_arafa_tone' if _tone else 'o_arafa_chip o_arafa_label')"/>
<div t-att-class="'o_arafa_opts' + (' o_tones' if _tone else '')" t-attf-id="o_arafa_f_#{{_g[0]}}"><button type="button" t-att-class="_look" data-value="" t-att-aria-pressed="'false' if any(o[2] for o in _g[2]) else 'true'" t-att-aria-label="'All colours' if _tone else None"><i t-if="_tone" aria-hidden="true">All</i><t t-else="">All</t></button>
<button t-foreach="_g[2]" t-as="_o" type="button" t-att-class="_look" t-att-data-value="_o[0]" t-att-title="_o[1] if _tone else None" t-att-aria-pressed="'true' if _o[2] else 'false'" t-att-disabled="None if _o[2] or _o[3] else 'disabled'"><t t-if="_tone"><i aria-hidden="true"/><span class="visually-hidden" t-esc="_o[1]"/></t><t t-else="" t-esc="_o[1]"/></button></div></section></t>
<div class="o_arafa_panel_end"><button type="button" class="o_no_wait_lazy_js btn btn-outline-primary o_arafa_clear">Clear all filters</button><button type="button" class="o_no_wait_lazy_js btn btn-primary o_arafa_done">Done</button></div>
</div>
</div>
<p t-if="original_search and products" class="o_arafa_shop_note">No results for “<t t-esc="original_search"/>”. Showing results for “<t t-esc="search"/>”.</p>
<div t-if="category" class="o_arafa_shop_intro" id="category_header" data-editor-message="Drag building blocks here to customize the header of this category." t-field="category.website_description"/>
<t t-set="card_batch" t-value="list(set([c.id for c in search_product]))"/>
<t t-set="card_variants" t-value="request.env['product.template'].browse(card_batch).product_variant_ids.ids"/>
<div t-if="search_product" class="o_arafa_grid"><t t-foreach="search_product" t-as="_p"><t t-call="arafa_custom.look_card"><t t-set="card" t-value="_p"/></t></t></div>
<p t-elif="_nf" class="o_arafa_empty">No pieces match these filters. <button type="button" class="o_no_wait_lazy_js btn btn-link o_arafa_clear">Clear all filters</button></p>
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
