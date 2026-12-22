# Builds look_base.xml and look_product.xml from the .scss and .js files (needs libsass-compatible "sass" and lxml)
import os; D = os.path.dirname(os.path.abspath(__file__)) + "/"
import sass,re
from lxml import etree
def css(f):
    c=sass.compile(filename=f,output_style='compact');c=re.sub(r'/\*.*?\*/','',c,flags=re.S).replace('@charset "UTF-8";','').replace('\ufeff','')
    c=re.sub(r'\n+','\n',c).replace(' > ',' ').strip(); assert not set('<>&')&set(c)
    return c
F='https://fonts.googleapis.com/css2?family=Playfair+Display:ital,wght@0,400..700;1,400..700&amp;family=Raleway:wght@400;500;600;700&amp;display=swap'
base=f'''<t t-name="arafa_custom.look_base">
<link t-ignore="true" rel="stylesheet" href="{F}"/>
<style t-ignore="true" type="text/css">
{css(D+'lbase.scss')}
</style>
<script t-ignore="true" type="text/javascript">
{open(D+'lbase.js').read()}
</script>
</t>'''
prod=f'''<data inherit_id="website_sale.product">
<xpath expr="//section[@id='product_detail']" position="before">
<t t-call="arafa_custom.look_base"/>
<style t-ignore="true" type="text/css">
{css(D+'lprod.scss')}
</style>
<style t-ignore="true" t-if="product.sudo().uom_id.category_id == request.env.ref('uom.uom_categ_length').sudo()" type="text/css">
#wrapwrap #product_detail .product_price .oe_price::after {{ content: " / m"; font: 400 15px/22px Raleway, Arial, sans-serif; color: #50453E; }}
#wrapwrap .o_wsale_product_page #product_detail #o-carousel-product .o_carousel_product_outer {{ aspect-ratio: 3 / 2; }}
</style>
</xpath>
<xpath expr="//h1[@itemprop='name']" position="before">
<t t-set="_ar_categ" t-value="category or product.public_categ_ids[:1]"/>
<p t-if="_ar_categ" class="o_arafa_label o_arafa_pcat"><a t-attf-href="/shop/category/#{{slug(_ar_categ)}}" t-esc="_ar_categ.name"/></p>
</xpath>
<xpath expr="//section[@id='product_detail']" position="after">
<!-- Colour options named only by a code get a small photo of that colour -->
<t t-foreach="product.attribute_line_ids" t-as="_ar_line"><t t-if="_ar_line.attribute_id.display_type == 'radio' and 'color' in _ar_line.attribute_id.name.lower()">
<t t-foreach="_ar_line.product_template_value_ids" t-as="_ar_val"><t t-set="_ar_var" t-value="product.product_variant_ids.filtered(lambda v: _ar_val in v.product_template_attribute_value_ids and not v.website_hidden)[:1]"/>
<i t-if="_ar_var and _ar_var.with_context(bin_size=True).image_variant_128" class="d-none" t-att-data-ar-swatch="_ar_val.id" t-att-data-src="website.image_url(_ar_var, 'image_128')"/></t></t></t>
<script t-ignore="true" type="text/javascript">
{open(D+'lprod.js').read()}
</script>
</xpath>
</data>'''
for n,x in(('look_base',base),('look_product',prod)): etree.fromstring(x);open(D+n+'.xml','w').write(x);print(n,len(x))
