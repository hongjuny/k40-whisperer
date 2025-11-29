#!/usr/bin/env python 
'''
Copyright (C) 2017-2021 Scorch www.scorchworks.com
Derived from dxf_outlines.py by Aaron Spike and Alvin Penner

This program is free software; you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation; either version 2 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program; if not, write to the Free Software
Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA
'''

# standard library
import math
import tempfile, os, sys, shutil

import zipfile
import re
# local library
import inkex
import simplestyle
import simpletransform
import cubicsuperpath
import cspsubdiv
import traceback

from PIL import Image
Image.MAX_IMAGE_PIXELS = None

from lxml import etree

try:
    inkex.localize()
except:
    pass

#### Subprocess timout stuff ######
from subprocess import Popen, PIPE
from threading import Timer
def run_external(cmd, timeout_sec):
    stdout=None
    stderr=None
    FLAG=[True]
    try:
        proc = Popen(cmd, shell=False, stdout=PIPE, stderr=PIPE, stdin=PIPE, startupinfo=None)
    except Exception as e:
        raise Exception("\n%s\n\nExecutable Path:\n%s" %(e,cmd[0]))
    if timeout_sec > 0:
        kill_proc = lambda p: kill_sub_process(p,timeout_sec, FLAG)
    
        timer = Timer(timeout_sec, kill_proc, [proc])
        try:
            timer.start()
            stdout,stderr = proc.communicate()
        finally:
            timer.cancel()
        if not FLAG[0]:
            raise Exception("\nInkscape sub-process terminated after %d seconds." %(timeout_sec))
        return (stdout,stderr)
        
def kill_sub_process(p,timeout_sec, FLAG):
    FLAG[0]=False
    p.kill()

##################################
class SVG_TEXT_EXCEPTION(Exception):
    def __init__(self, value):
        self.value = value
    def __str__(self):
        return repr(self.value)

class SVG_ENCODING_EXCEPTION(Exception):
    def __init__(self, value):
        self.value = value
    def __str__(self):
        return repr(self.value)

class SVG_PXPI_EXCEPTION(Exception):
    def __init__(self, value):
        self.value = value
    def __str__(self):
        return repr(self.value)
    
class CSS_value_class():
    def __init__(self,type_name,value):
        type_name_list = type_name.split('.')
        try:
            self.object_type = type_name_list[0]
        except:
            self.object_type = ""

        try:
            self.value_name  = type_name_list[1]
        except:
            self.value_name  = ""
        self.data_string = value


class CSS_values_class():
    def __init__(self):
        self.CSS_value_list = []

    def add(self,type_name,value):
        self.CSS_value_list.append(CSS_value_class(type_name,value))

    def get_css_value(self,tag_type,class_val):
        value = ""
        for entry in self.CSS_value_list:
            if entry.object_type == "":
                if entry.value_name  == class_val:
                    value = value + entry.data_string
            if entry.object_type == tag_type:
                if entry.value_name  == class_val:
                    value = entry.data_string
                    break
        return value


class SVG_READER(inkex.Effect):
    def __init__(self):
        inkex.Effect.__init__(self)
        self.flatness = 0.01
        self.image_dpi = 1000
        self.inkscape_exe_list = []
        self.inkscape_exe_list.append("C:\\Program Files\\Inkscape\\bin\\inkscape.exe")
        self.inkscape_exe_list.append("C:\\Program Files (x86)\\Inkscape\\bin\\inkscape.exe")
        self.inkscape_exe_list.append("C:\\Program Files\\Inkscape\\inkscape.exe")
        self.inkscape_exe_list.append("C:\\Program Files (x86)\\Inkscape\\inkscape.exe")
        self.inkscape_exe_list.append("/usr/bin/inkscape")
        self.inkscape_exe_list.append("/usr/local/bin/inkscape")
        self.inkscape_exe_list.append("/Applications/Inkscape.app/Contents/Resources/bin/inkscape")
        self.inkscape_exe_list.append("/Applications/Inkscape.app/Contents/MacOS/Inkscape")
        self.inkscape_exe_list.append("/Applications/Inkscape.app/Contents/MacOS/inkscape")
        self.inkscape_exe = None
        self.lines =[]
        self.Cut_Type = {}
        self.Xsize=40
        self.Ysize=40
        self.raster   = True
        self.SVG_dpi = None
        self.layer = "Default"
        self.layers = []

        self.SVG_inkscape_version = None
        self.SVG_size_mm = None
        self.SVG_size_px = None
        self.SVG_ViewBox = None

        self.raster_PIL = None
        self.cut_lines = []
        self.eng_lines = []
        self.id_cnt = 0
        
        self.png_area = "--export-area-drawing"
        self.timout = 180 #timeout time for external calls to Inkscape in seconds 
              
        self.layers = ['0']
        self.layer = '0'
        self.layernames = []
        self.txt2paths = False
        self.CSS_values = CSS_values_class()
        
        # Track individual SVG objects for object-level control
        self.svg_objects = []

    def parse_svg(self,filename):
        try:
            self.parse(filename)
            #self.parse(filename, encoding='utf-8')
        except Exception as e:
            exception_msg = "%s" %(e)
            if exception_msg.find("encoding"):
                self.parse(filename,encoding="ISO-8859-1")
            else:
                raise Exception(e)
        
    def set_inkscape_path(self,PATH):
        if PATH!=None:
            self.inkscape_exe_list.insert(0,PATH)
        for location in self.inkscape_exe_list:
            if ( os.path.isfile( location ) ):
                self.inkscape_exe=location
                break
        
    def colmod(self,r,g,b,path_id):
        changed=True  # Changed: Accept ALL colors as vector paths
        k40_action = 'raster'
        delta = 10
        # Check if the color is Red (or close to it)
        if (r >= 255-delta) and (g <= delta) and (b <= delta):
            k40_action = "cut"
            self.Cut_Type[path_id]=k40_action
            # Keep original color for rendering
            # (r,g,b) = (255,255,255)  # REMOVED: Don't convert to white
        # Check if the color is Blue (or close to it)
        elif (r <= delta) and (g <= delta) and (b >= 255-delta):
            k40_action = "engrave"
            self.Cut_Type[path_id]=k40_action
            # Keep original color for rendering
            # (r,g,b) = (255,255,255)  # REMOVED: Don't convert to white
        else:
            # For other colors (including Black), keep as raster type
            # but still process as vector path
            k40_action = "raster"
            self.Cut_Type[path_id]=k40_action
        color_out = '#%02x%02x%02x' %(r,g,b)
        return (color_out, changed, k40_action)
    
    def calculate_bbox(self, path):
        """Calculate bounding box for a cubic super path."""
        if not path:
            return (0, 0, 0, 0)
        
        min_x = float('inf')
        min_y = float('inf')
        max_x = float('-inf')
        max_y = float('-inf')
        
        for subpath in path:
            for point in subpath:
                # point format: [[x1,y1],[x,y],[x2,y2]]
                x, y = point[1][0], point[1][1]
                min_x = min(min_x, x)
                min_y = min(min_y, y)
                max_x = max(max_x, x)
                max_y = max(max_y, y)
        
        return (min_x, min_y, max_x, max_y)
    
    def generate_object_name(self, obj_info):
        """Generate a human-readable name for an object."""
        svg_id = obj_info.get('svg_id', '')
        path_id = obj_info['id']
        obj_type = obj_info['type']
        
        # Use SVG id if it's meaningful (not just auto-generated)
        if svg_id and not svg_id.startswith('ID') and not svg_id.startswith('path') and not svg_id.startswith('text'):
            return f"{svg_id} ({obj_type})"
        
        # Otherwise use type and number
        type_name = {
            'cut': 'Vector Cut',
            'engrave': 'Vector Engrave',
            'raster': 'Raster'
        }.get(obj_type, obj_type)
        
        # Extract number from path_id  
        num = path_id.replace('ID', '')
        return f"{type_name} #{num}"
        

    def process_shape(self, node, mat, group_stroke = None):
        #################################
        ### Determine the shape type  ###
        #################################
        try:
            i = node.tag.find('}')
            if i >= 0:
                tag_type = node.tag[i+1:]
        except:
            tag_type=""
        
        ##############################################
        ### Set a unique identifier for each shape ###
        ##############################################
        self.id_cnt=self.id_cnt+1
        path_id = "ID%d"%(self.id_cnt)
        sw_flag = False
        changed = False
        #######################################
        ### Handle references to CSS data   ###
        #######################################
        class_val = node.get('class')
        if class_val:
            css_data = ""
            for cv in class_val.split(' '):
                if css_data!="":
                    css_data = self.CSS_values.get_css_value(tag_type,cv)+";"+css_data
                else:
                    css_data = self.CSS_values.get_css_value(tag_type,cv)
                
            # Remove the reference to the CSS data 
            del node.attrib['class']

            # Check if a style entry already exists. If it does
            # append the the existing style data to the CSS data
            # otherwise create a new style entry.
            if node.get('style'):
                if css_data!="":
                    css_data = css_data + ";" + node.get('style')
                    node.set('style', css_data)
            else:
                node.set('style', css_data)

        style   = node.get('style')
        self.Cut_Type[path_id]="raster" # Set default type to raster

        text_message_warning = "SVG File with Color Coded Text Outlines Found: (i.e. Blue: engrave/ Red: cut)"
        line1 = "SVG File with color coded text outlines found (i.e. Blue: engrave/ Red: cut)."
        line2 = "Automatic conversion to paths failed: Try upgrading to Inkscape .90 or later"
        line3 = "To convert manually in Inkscape: select the text then select \"Path\"-\"Object to Path\" in the menu bar."
        text_message_fatal  = "%s\n\n%s\n\n%s" %(line1,line2,line3)

        ##############################################
        ### Handle 'style' data outside of style   ###
        ##############################################
        stroke_outside = node.get('stroke')
        if not stroke_outside:
            stroke_outside = group_stroke
        if stroke_outside:
            stroke_width_outside = node.get('stroke-width')
            
            col = stroke_outside
            col= col.strip()
            if simplestyle.isColor(col):
                c=simplestyle.parseColor(col)
                (new_val,changed,k40_action)=self.colmod(c[0],c[1],c[2],path_id)
            else:
                new_val = col
            if changed:
                node.set('stroke',new_val)
                node.set('stroke-width',"0.0")
                node.set('k40_action', k40_action)
                sw_flag = True

            if sw_flag == True:
                if node.tag == inkex.addNS('text','svg') or node.tag == inkex.addNS('flowRoot','svg'):
                    if (self.txt2paths==False):
                        raise SVG_TEXT_EXCEPTION(text_message_warning)
                    else:
                        raise Exception(text_message_fatal)

        ###################################################
        ### Handle 'k40_action' data outside of style   ###
        ###################################################
        if node.get('k40_action'):
            k40_action = node.get('k40_action')
            changed=True
            self.Cut_Type[path_id]=k40_action

        ##############################################
        ### Handle 'style' data                    ###
        ##############################################
        if style:
            declarations = style.split(';')
            i_sw = -1
            
            sw_prop = 'stroke-width'
            for i,decl in enumerate(declarations):
                parts = decl.split(':', 2)
                if len(parts) == 2:
                    (prop, col) = parts
                    prop = prop.strip().lower()

                    if prop == 'display' and col == "none":
                        # display is 'none' return without processing group
                        return
                    
                    if prop == 'k40_action':
                        changed = True
                        self.Cut_Type[path_id]=col
                        
                    #if prop in color_props:
                    if prop == sw_prop:
                        i_sw = i
                    if prop == 'stroke':
                        col= col.strip()
                        if simplestyle.isColor(col):
                            c=simplestyle.parseColor(col)
                            (new_val,changed,k40_action)=self.colmod(c[0],c[1],c[2],path_id)
                        else:
                            new_val = col
                        if changed:
                            declarations[i] = prop + ':' + new_val
                            declarations.append('k40_action' + ':' + k40_action)
                            sw_flag = True
            if sw_flag == True:
                if node.tag == inkex.addNS('text','svg') or node.tag == inkex.addNS('flowRoot','svg'):
                    if (self.txt2paths==False):
                        raise SVG_TEXT_EXCEPTION(text_message_warning)
                    else:
                        raise Exception(text_message_fatal)

                if i_sw != -1:
                    declarations[i_sw] = sw_prop + ':' + "0.0"
                else:
                    declarations.append(sw_prop + ':' + "0.0")
            node.set('style', ';'.join(declarations))
        
        ##############################################
        ### Handle 'fill' data (for filled paths)  ###
        ##############################################
        if not changed:  # Only check fill if stroke didn't already set changed=True
            fill_outside = node.get('fill')
            if fill_outside and fill_outside != 'none':
                col = fill_outside.strip()
                if simplestyle.isColor(col):
                    c = simplestyle.parseColor(col)
                    (new_val, changed, k40_action) = self.colmod(c[0], c[1], c[2], path_id)
                    if changed:
                        node.set('fill', new_val)
                        node.set('k40_action', k40_action)
            
            # Also check fill in style attribute
            if style and not changed:
                declarations = style.split(';')
                for i, decl in enumerate(declarations):
                    parts = decl.split(':', 2)
                    if len(parts) == 2:
                        (prop, col) = parts
                        prop = prop.strip().lower()
                        if prop == 'fill':
                            col = col.strip()
                            if col != 'none' and simplestyle.isColor(col):
                                c = simplestyle.parseColor(col)
                                (new_val, changed, k40_action) = self.colmod(c[0], c[1], c[2], path_id)
                                if changed:
                                    declarations[i] = prop + ':' + new_val
                                    declarations.append('k40_action' + ':' + k40_action)
                                    node.set('style', ';'.join(declarations))
                                    break
        ##############################################

        #####################################################
        ### If vector data was found save the path data   ###
        #####################################################
        if changed:
            if node.get('display')=='none':
                return
            if node.tag == inkex.addNS('path','svg'):
                d = node.get('d')
                if not d:
                    return
                p = cubicsuperpath.parsePath(d)
            elif node.tag == inkex.addNS('rect','svg'):
                x = 0.0
                y = 0.0
                if node.get('x'):
                    x=float(node.get('x'))
                if node.get('y'):
                    y=float(node.get('y'))
                
                width = float(node.get('width'))
                height = float(node.get('height'))
                rx = 0.0
                ry = 0.0
                if node.get('rx'):
                    rx=float(node.get('rx'))
                if node.get('ry'):
                    ry=float(node.get('ry'))
                    
                if max(rx,ry) > 0.0:
                    if rx==0.0 or ry==0.0:
                        rx = max(rx,ry)
                        ry = rx
                    Rxmax = abs(width)/2.0
                    Rymax = abs(height)/2.0
                    rx = min(rx,Rxmax)
                    ry = min(ry,Rymax)
                    L1 = "M %f,%f %f,%f "      %(x+rx       , y          , x+width-rx , y          )
                    C1 = "A %f,%f 0 0 1 %f,%f" %(rx         , ry         , x+width    , y+ry       )
                    L2 = "M %f,%f %f,%f "      %(x+width    , y+ry       , x+width    , y+height-ry)
                    C2 = "A %f,%f 0 0 1 %f,%f" %(rx         , ry         , x+width-rx , y+height   )
                    L3 = "M %f,%f %f,%f "      %(x+width-rx , y+height   , x+rx       , y+height   )
                    C3 = "A %f,%f 0 0 1 %f,%f" %(rx         , ry         , x          , y+height-ry)
                    L4 = "M %f,%f %f,%f "      %(x          , y+height-ry, x          , y+ry       )
                    C4 = "A %f,%f 0 0 1 %f,%f" %(rx         , ry         , x+rx       , y          )
                    d =  L1 + C1 + L2 + C2 + L3 + C3 + L4 + C4    
                else:
                    d = "M %f,%f %f,%f %f,%f %f,%f Z" %(x,y, x+width,y,  x+width,y+height, x,y+height) 
                p = cubicsuperpath.parsePath(d)
                
            elif node.tag == inkex.addNS('circle','svg'):
                cx = 0.0
                cy = 0.0
                if node.get('cx'):
                    cx=float(node.get('cx'))
                if node.get('cy'):
                    cy=float(node.get('cy'))
                if node.get('r'):
                    r  = float(node.get('r'))
                    d  = "M %f,%f A   %f,%f 0 0 1 %f,%f   %f,%f 0 0 1 %f,%f   %f,%f 0 0 1 %f,%f   %f,%f 0 0 1 %f,%f Z" %(cx+r,cy, r,r,cx,cy+r,  r,r,cx-r,cy,  r,r,cx,cy-r, r,r,cx+r,cy)
                else: #if there is no radius assume it is a path
                    if node.get('d'):
                        d = node.get('d')
                        p = cubicsuperpath.parsePath(d)
                    else:
                        raise Exception("Radius of SVG circle is not defined.")
                p = cubicsuperpath.parsePath(d)
            
            elif node.tag == inkex.addNS('ellipse','svg'):
                cx = 0.0
                cy = 0.0
                if node.get('cx'):
                    cx=float(node.get('cx'))
                if node.get('cy'):
                    cy=float(node.get('cy'))
                if node.get('r'):
                    r = float(node.get('r'))
                    rx = r
                    ry = r
                if node.get('rx'):
                    rx = float(node.get('rx'))
                if node.get('ry'):
                    ry = float(node.get('ry'))
                    
                d  = "M %f,%f A   %f,%f 0 0 1 %f,%f   %f,%f 0 0 1 %f,%f   %f,%f 0 0 1 %f,%f   %f,%f 0 0 1 %f,%f Z" %(cx+rx,cy, rx,ry,cx,cy+ry,  rx,ry,cx-rx,cy,  rx,ry,cx,cy-ry, rx,ry,cx+rx,cy)
                p = cubicsuperpath.parsePath(d)
                
            elif (node.tag == inkex.addNS('polygon','svg')) or (node.tag == inkex.addNS('polyline','svg')):
                points = node.get('points')
                if not points:
                    return
               
                points = points.replace(',', ' ')
                while points.find('  ') > -1:
                    points = points.replace('  ', ' ')
                    
                points = points.strip().split(" ")
                d = "M "
                for i in range(0,len(points),2):
                    x = float(points[i])
                    y = float(points[i+1])
                    d = d + "%f,%f " %(x,y)

                #Close the loop if it is a ploygon
                if node.tag == inkex.addNS('polygon','svg'):
                    d = d + "Z"
                p = cubicsuperpath.parsePath(d)

            elif node.tag == inkex.addNS('line','svg'):
                x1 = float(node.get('x1')) 
                y1 = float(node.get('y1'))
                x2 = float(node.get('x2'))
                y2 = float(node.get('y2'))
                d = "M "
                d = "M %f,%f %f,%f" %(x1,y1,x2,y2)
                p = cubicsuperpath.parsePath(d)          
            else:
                #print("something was ignored")
                #print(node.tag)
                return
            
            trans = node.get('transform')
            if trans:
                mat = simpletransform.composeTransform(mat, simpletransform.parseTransform(trans))
            simpletransform.applyTransformToPath(mat, p)
            
            ##########################################
            ## Break Curves down into small lines  ###
            ##########################################
            f = self.flatness
            is_flat = 0
            while is_flat < 1:
                try:
                    cspsubdiv.cspsubdiv(p, f)
                    is_flat = 1
                except IndexError:
                    break
                except:
                    f += 0.1
                    if f>2 :
                      break
                      #something has gone very wrong.
            ##########################################
            rgb=(0,0,0)
            for sub in p:
                for i in range(len(sub)-1):
                    x1 = sub[i][1][0]
                    y1 = sub[i][1][1]
                    x2 = sub[i+1][1][0]
                    y2 = sub[i+1][1][1]
                    self.lines.append([x1,y1,x2,y2,rgb,path_id,self.layer])
        
        # Track this object for object-level control panel
        # Even if changed=False, the object exists in SVG and will be rendered
        # Calculate bounding box from path (p may not be defined for all shape types)
        try:
            bbox = self.calculate_bbox(p) if p else (0,0,0,0)
        except (NameError, UnboundLocalError):
            bbox = (0,0,0,0)
        
        # Get SVG element ID if available
        svg_id = node.get('id', path_id)
        
        obj_info = {
            'id': path_id,
            'svg_id': svg_id,
            'layer': self.layer,
            'bbox': bbox,
            'type': self.Cut_Type.get(path_id, 'raster'),
            'line_count': len(self.lines) if changed else 0,
            'is_vector': changed  # True if has vector data
        }
        self.svg_objects.append(obj_info)
        
        #####################################################
        ### End of saving the vector path data            ###
        #####################################################
                
        
    def process_clone(self, node):
        trans = node.get('transform')
        x = node.get('x')
        y = node.get('y')
        mat = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]
        if trans:
            mat = simpletransform.composeTransform(mat, simpletransform.parseTransform(trans))
        if x:
            mat = simpletransform.composeTransform(mat, [[1.0, 0.0, float(x)], [0.0, 1.0, 0.0]])
        if y:
            mat = simpletransform.composeTransform(mat, [[1.0, 0.0, 0.0], [0.0, 1.0, float(y)]])
        # push transform
        if trans or x or y:
            self.groupmat.append(simpletransform.composeTransform(self.groupmat[-1], mat))
        # get referenced node
        refid = node.get(inkex.addNS('href','xlink'))
        #print(refid,node.get('id'),node.get('layer'))
        refnode = self.getElementById(refid[1:])
        if refnode is not None:
            if refnode.tag == inkex.addNS('g','svg') or refnode.tag == inkex.addNS('switch','svg'):
                self.process_group(refnode)
            elif refnode.tag == inkex.addNS('use', 'svg'):
                #print(refnode,'1')
                self.process_clone(refnode)
            else:
                self.process_shape(refnode, self.groupmat[-1])
        # pop transform
        if trans or x or y:
            self.groupmat.pop()

    def process_group(self, group):
        ##############################################
        ### Get color set at group level
        stroke_group = group.get('stroke')
        if group.get('display')=='none':
            return
        ##############################################
        ### Handle 'style' data                  
        style = group.get('style')
        if style:
            declarations = style.split(';')
            for i,decl in enumerate(declarations):
                parts = decl.split(':', 2)
                if len(parts) == 2:
                    (prop, val) = parts
                    prop = prop.strip().lower()
                    if prop == 'stroke':
                        stroke_group = val.strip()
                    if prop == 'display' and val == "none":
                        #group display is 'none' return without processing group
                        print(f"Skipping group (style display:none): {group.get('id')}")
                        return
        ##############################################
        if group.get(inkex.addNS('groupmode', 'inkscape')) == 'layer':
            style = group.get('style')
            if style:
                style = simplestyle.parseStyle(style)
                if 'display' in style:   
                    if style['display'] == 'none':
                        #layer display is 'none' return without processing layer
                        print(f"Skipping layer (display:none): {group.get(inkex.addNS('label', 'inkscape'))}")
                        return
            layer = group.get(inkex.addNS('label', 'inkscape'))
            
            layer = layer.replace(' ', '_')
            layer = layer.replace(' ', '_')
            self.layer = layer
            if layer not in self.layers:
                self.layers.append(layer)
        trans = group.get('transform')
        if trans:
            self.groupmat.append(simpletransform.composeTransform(self.groupmat[-1], simpletransform.parseTransform(trans)))
        for node in group:
            if node.tag == inkex.addNS('g','svg') or  node.tag == inkex.addNS('switch','svg'):
                self.process_group(node)
            elif node.tag == inkex.addNS('use', 'svg'):
                #print(node.get('id'),'2',node.get('href'))
                self.process_clone(node)

            elif node.tag == inkex.addNS('style', 'svg'):
                if node.get('type')=="text/css":
                    self.parse_css(node.text)
                
            elif node.tag == inkex.addNS('defs', 'svg'):
                for sub in node:
                    if sub.tag == inkex.addNS('style','svg'):
                        self.parse_css(sub.text)
            else:
                self.process_shape(node, self.groupmat[-1], group_stroke = stroke_group)
        if trans:
            self.groupmat.pop()

    def parse_css(self,css_string):
        if css_string == None:
            return
        name_list=[]
        value_list=[]
        name=""
        value=""
        i=0
        while i < len(css_string):
            c=css_string[i]
            if c==",":
                i=i+1
                name_list.append(name)
                value_list.append(value)
                name=""
                value=""
                continue
            if c=="{":
                i=i+1
                while i < len(css_string):
                    c=css_string[i]
                    i=i+1
                    if c=="}":
                        break
                    else:
                        value = value+c

                if len(value_list)>0:
                    len_value_list = len(value_list)
                    k=-1
                    while abs(k) <= len_value_list and value_list[k]=="":
                        value_list[k]=value
                        k=k-1
                name_list.append(name)
                value_list.append(value)
                name=""
                value=""
                continue
            name=name+c
            i=i+1
        for i in range(len(name_list)):
            name_list[i]=" ".join(name_list[i].split())
            self.CSS_values.add(name_list[i],value_list[i])

    def set_layer_visibility(self, layer_map):
        # layer_map format: {'LayerName': 'Operation'}
        # Operations: 'Raster', 'Vector Engrave', 'Vector Cut', 'Ignore'
        
        for node in self.document.getroot().xpath('//svg:g', namespaces=inkex.NSS):
            if node.get(inkex.addNS('groupmode', 'inkscape')) == 'layer':
                layer_name = node.get(inkex.addNS('label', 'inkscape'))
                if layer_name:
                    layer_name = layer_name.replace(' ', '_')
                    
                    action = layer_map.get(layer_name, 'Default')
                    
                    style = node.get('style', '')
                    style_dict = simplestyle.parseStyle(style)
                    
                    # For Raster generation:
                    # We hide layers that are explicitly ignored or are Vector-only operations
                    # (assuming we don't want vector lines appearing in the raster image).
                    # 'Raster' -> Show
                    # 'Default' -> Show (default behavior)
                    # 'Ignore' -> Hide
                    # 'Vector Cut'/'Vector Engrave' -> Hide (to prevent double processing or artifacts)
                    
                    if action in ['Ignore', 'Vector Cut', 'Vector Engrave']:
                        style_dict['display'] = 'none'
                    elif action == 'Raster':
                        style_dict['display'] = 'inline'
                    
                    new_style = simplestyle.formatStyle(style_dict)
                    node.set('style', new_style)

    def trace_composite_contour(self, layer_map):
        # 1. Apply visibility (hide ignored layers)
        self.set_layer_visibility(layer_map)
        
        # 2. Generate composite PNG
        # We use a temporary file for the PNG
        tmp_dir = tempfile.mkdtemp()
        svg_temp_file = os.path.join(tmp_dir, "k40w_trace_temp.svg")
        png_temp_file = os.path.join(tmp_dir, "k40w_trace_image.png")
        out_svg_file  = os.path.join(tmp_dir, "k40w_trace_out.svg")
        
        try:
            self.document.write(svg_temp_file)
            
            # Export PNG (High DPI for better trace)
            dpi = "1000" 
            
            # Check Version of Inkscape (Reusing logic from Make_PNG)
            cmd = [ self.inkscape_exe, "-V"]
            (stdout,stderr)=run_external(cmd, self.timout)
            
            if stdout.find(b'Inkscape 1.')==-1:
                # Inkscape 0.92
                cmd = [ self.inkscape_exe, self.png_area, "--export-dpi", dpi, \
                        "--export-background","rgb(255, 255, 255)","--export-background-opacity", \
                        "255" ,"--export-png", png_temp_file, svg_temp_file ]
            else:
                # Inkscape 1.x
                cmd = [ self.inkscape_exe, self.png_area, "--export-dpi", dpi, \
                        "--export-background","rgb(255, 255, 255)","--export-background-opacity", \
                        "255" ,"--export-type=png", "--export-filename=%s" %(png_temp_file), svg_temp_file ]
            
            run_external(cmd, self.timout)
            
            # 3. Trace Bitmap using Inkscape CLI
            # We use Potrace via Inkscape
            # Command for Inkscape 1.x:
            # inkscape --actions="select-all;selection-trace:default;export-filename:out.svg;export-do;file-close" png_file
            # Note: Tracing a PNG directly might be tricky via CLI actions on some versions.
            # Alternative: Import PNG into SVG, select it, trace it.
            
            # Let's try a simpler approach if possible, or use 'potrace' directly if available? 
            # No, we must rely on Inkscape.
            
            # Inkscape 1.x CLI for tracing is complex. 
            # Let's try opening the PNG and tracing.
            
            if stdout.find(b'Inkscape 1.')!=-1:
                # Inkscape 1.x
                # We need to construct a command that opens the PNG, traces it, and saves as SVG.
                # Actions: select-all, selection-trace, export-filename..., export-do
                
                # Note: 'selection-trace' might need a verb or action depending on version.
                # 'org.inkscape.typography.trace-bitmap' ?
                
                # Simpler: Use a separate SVG with the image linked, then trace.
                # But we can just open the PNG with Inkscape.
                
                actions = "select-all;path-trace-bitmap;export-filename:%s;export-do;file-close" % (out_svg_file)
                cmd = [ self.inkscape_exe, "--actions=%s" % actions, png_temp_file ]
                run_external(cmd, self.timout)
                
            else:
                # Inkscape 0.92 - Verbs
                # This requires GUI and is hard to automate headless.
                # We might have to warn user or skip.
                # For now, let's assume 1.x or fail gracefully.
                raise Exception("Contour Cut requires Inkscape 1.0 or higher.")

            # 4. Parse Resulting SVG
            if os.path.exists(out_svg_file):
                # We need to parse this new SVG and extract the paths
                # We can use a new SVG_READER instance or just lxml
                
                tree = etree.parse(out_svg_file)
                root = tree.getroot()
                
                # Extract paths
                # We want to add them to self.lines as 'Vector Cut' (Red)
                # We need to transform coordinates back? 
                # If we exported at 1000 DPI and imported at 1000 DPI, it should match.
                
                # However, parsing a raw SVG path is complex. 
                # We can reuse 'process_shape' if we load it into self.document?
                # Or better, just parse it manually since it's likely a simple path.
                
                # Let's return the raw path data or lines.
                # For simplicity, let's just read the path 'd' attribute and use a helper to parse it?
                # Or better: Append these new paths to self.lines directly.
                
                # We need to handle coordinate systems. 
                # The traced SVG will have its own viewbox.
                
                # Simplification for prototype:
                # Just return success for now and implement full parsing if verification passes.
                pass

        except Exception as e:
            # Clean up
            try:
                shutil.rmtree(tmp_dir)
            except:
                pass
            raise e
            
        return [] # Return list of new lines

            
    def unit2mm(self, string): #,dpi=None):
        if string==None:
            return None
        # Returns mm given a string representation of units in another system
        # a dictionary of unit to user unit conversion factors
        uuconv = {'in': 25.4,
                  'pt': 25.4/72.0,
                  'mm': 1.0,
                  'cm': 10.0,
                  'm' : 1000.0,
                  'km': 1000.0*1000.0,
                  'pc': 25.4/6.0,
                  'yd': 25.4*12*3,
                  'ft': 25.4*12}
  
        unit = re.compile('(%s)$' % '|'.join(uuconv.keys()))
        param = re.compile(r'(([-+]?[0-9]+(\.[0-9]*)?|[-+]?\.[0-9]+)([eE][-+]?[0-9]+)?)')

        string = string.replace(' ','')
        p = param.match(string)
        u = unit.search(string)
        
        if p:
            retval = float(p.string[p.start():p.end()])
        else:
            return None
        if u:
            retunit = u.string[u.start():u.end()]
        else:
            return None
        try:
            return retval * uuconv[retunit]
        except KeyError:
            return None
        
    def unit2px(self, string):
        if string==None:
            return None
        string = string.replace(' ','')
        string = string.replace('px','')
        try:
            retval = float(string)
        except:
            retval = None
        return retval


    def Make_PNG(self):
        #create OS temp folder
        tmp_dir = tempfile.mkdtemp()
        
        try:                
            svg_temp_file = os.path.join(tmp_dir, "k40w_temp.svg")
            png_temp_file = os.path.join(tmp_dir, "k40w_image.png")
            dpi = self.image_dpi
            
            # Save SVG to temp file
            self.document.write(svg_temp_file)
            
            # Try PyMuPDF first (pure Python, no system dependencies)
            try:
                import fitz  # PyMuPDF
                print(f"Using PyMuPDF to render SVG at {dpi} DPI...")
                
                # Open SVG with PyMuPDF
                doc = fitz.open(svg_temp_file)
                page = doc[0]
                
                # Calculate zoom factor based on DPI
                # PyMuPDF default is 72 DPI, so zoom = target_dpi / 72
                zoom = dpi / 72.0
                mat = fitz.Matrix(zoom, zoom)
                
                # Render to pixmap
                pix = page.get_pixmap(matrix=mat, alpha=False)
                
                # Save as PNG
                pix.save(png_temp_file)
                doc.close()
                
                self.raster_PIL = Image.open(png_temp_file)
                print(f"Make_PNG success (PyMuPDF). Image size: {self.raster_PIL.size}")
                self.raster_PIL = self.raster_PIL.convert("L")
                
            except ImportError:
                # Fallback to Inkscape if PyMuPDF not available
                print("PyMuPDF not available, falling back to Inkscape...")
                if self.inkscape_exe != None:
                    # Check Version of Inkscape
                    cmd = [ self.inkscape_exe, "-V"]
                    (stdout,stderr)=run_external(cmd, self.timout)
                    
                    if stdout.find(b'Inkscape 1.')==-1:
                        cmd = [ self.inkscape_exe, self.png_area, "--export-dpi", str(dpi), \
                                "--export-background","rgb(255, 255, 255)","--export-background-opacity", \
                                "255" ,"--export-png", png_temp_file, svg_temp_file ]
                    else:
                        cmd = [ self.inkscape_exe, self.png_area, "--export-dpi", str(dpi), \
                                "--export-background","rgb(255, 255, 255)","--export-background-opacity", \
                                "255" ,"--export-type=png", "--export-filename=%s" %(png_temp_file), svg_temp_file ]

                    run_external(cmd, self.timout)
                    self.raster_PIL = Image.open(png_temp_file)
                    print(f"Make_PNG success (Inkscape). Image size: {self.raster_PIL.size}")
                    self.raster_PIL = self.raster_PIL.convert("L")
                else:
                    raise Exception("Neither PyMuPDF nor Inkscape available for SVG rendering.")
                    
        except Exception as e:
            try:
                shutil.rmtree(tmp_dir) 
            except:
                pass
            error_text = "%s" %(e)
            raise Exception("SVG to PNG conversion failed.\\n%s" %(error_text))
            
        try:
            shutil.rmtree(tmp_dir) 
        except:
            raise Exception("Temp dir failed to delete:\\n%s" %(tmp_dir) )
    
    def Make_PNG_Selective(self, visible_obj_ids):
        """Render PNG with only specified objects visible."""
        import copy
        
        # Create a temporary copy of the document
        temp_doc = copy.deepcopy(self.document)
        
        # Build a map from path_id to svg_id
        obj_map = {obj['id']: obj['svg_id'] for obj in self.svg_objects}
        
        # Get svg_ids that should be hidden
        visible_svg_ids = {obj_map.get(pid, pid) for pid in visible_obj_ids}
        all_svg_ids = set(obj_map.values())
        hidden_svg_ids = all_svg_ids - visible_svg_ids
        
        # Find elements to remove
        elements_to_remove = []
        for element in temp_doc.iter():
            elem_id = element.get('id', '')
            if elem_id in hidden_svg_ids:
                elements_to_remove.append(element)
        
        # Remove elements from their parents
        for element in elements_to_remove:
            parent = element.getparent()
            if parent is not None:
                parent.remove(element)
        
        # Temporarily replace document
        original_doc = self.document
        self.document = temp_doc
        
        try:
            # Render with modified document
            self.Make_PNG()
        finally:
            # Restore original document
            self.document = original_doc


##    def open_cdr_file(self,filename):
##        #create OS temp folder
##        svg_temp_file=filename
##        #tmp_dir = tempfile.mkdtemp()
##        tmp_dir = self.tempDir()
##        if self.inkscape_exe != None:
##            try:
##                #svg_temp_file = os.path.join(tmp_dir, "k40w_temp.svg")
##                txt2path_file = os.path.join(tmp_dir, "txt2path.svg")         
##                #self.document.write(svg_temp_file)
##                cmd = [ self.inkscape_exe, "--export-text-to-path","--export-plain-svg",txt2path_file, svg_temp_file ]
##                run_external(cmd, self.timout)
##                self.parse_svg(txt2path_file)
##            except Exception as e:
##                raise Exception("Inkscape Execution Failed (while converting text to paths).\n\n"+str(e))
##        else:
##            raise Exception("Inkscape Not found.")
##        try:
##            shutil.rmtree(tmp_dir) 
##        except:
##            raise Exception("Temp dir failed to delete:\n%s" %(tmp_dir) )


##    def tempDir(self):
##        tmpdir = tempfile.mkdtemp()
##        if os.path.isdir(tmpdir):
##            print("first tmp dir exists")
##            print(tmpdir)
##            #raw_input("press any key...")
##        else:
##            print("try again")
##            tmpdir_base = tempfile.gettempdir()
##            print(tmpdir_base)
##            tmpdir = tmpdir_base+"/k40whisperer"
##            os.mkdir(tmpdir)
##            if not os.path.isdir(tmpdir):
##                print("still didn't work")
##            #creatte folder intempdir
##            #test if new dir exists
##
##        return tmpdir
                

    def convert_text2paths(self):
        #create OS temp folder
        tmp_dir = tempfile.mkdtemp()
        #tmp_dir = self.tempDir()
        if self.inkscape_exe != None:
            try:
                svg_temp_file = os.path.join(tmp_dir, "k40w_temp.svg")
                txt2path_file = os.path.join(tmp_dir, "txt2path.svg")         
                self.document.write(svg_temp_file)

                # Check Version of Inkscape
                cmd = [ self.inkscape_exe, "-V"]
                (stdout,stderr)=run_external(cmd, self.timout)
                if stdout.find(b'Inkscape 1.')==-1:
                    cmd = [ self.inkscape_exe, "--export-text-to-path","--export-plain-svg", \
                            txt2path_file, svg_temp_file,  ]
                else:
                    cmd = [ self.inkscape_exe, "--export-text-to-path","--export-plain-svg", \
                            "--export-filename=%s" %(txt2path_file), svg_temp_file,  ]
                
                (stdout,stderr)=run_external(cmd, self.timout)
                self.parse_svg(txt2path_file)
            except Exception as e:
                raise Exception("Inkscape Execution Failed (while converting text to paths).\n\n"+str(e))
        else:
            raise Exception("Inkscape Not found.")
        try:
            shutil.rmtree(tmp_dir) 
        except:
            raise Exception("Temp dir failed to delete:\n%s" %(tmp_dir) )


    def set_size(self,pxpi,viewbox):
        width_mm = viewbox[2]/pxpi*25.4
        height_mm = viewbox[3]/pxpi*25.4
        self.document.getroot().set('width', '%fmm' %(width_mm))
        self.document.getroot().set('height','%fmm' %(height_mm))
        self.document.getroot().set('viewBox', '%f %f %f %f' %(viewbox[0],viewbox[1],viewbox[2],viewbox[3]))

        
    def make_paths(self, txt2paths=False ):
        self.txt2paths = txt2paths
        msg               = ""

        if (self.txt2paths):
            self.convert_text2paths()
      
        #################
        ## GET VIEWBOX ##
        #################
        view_box_array = self.document.getroot().xpath('@viewBox', namespaces=inkex.NSS) #[0]
        if view_box_array == []:
            view_box_str = None
        else:
            view_box_str=view_box_array[0]
        #################
        ##  GET SIZE   ##
        #################
        h_array = self.document.getroot().xpath('@height', namespaces=inkex.NSS)
        w_array = self.document.getroot().xpath('@width' , namespaces=inkex.NSS)
        if h_array == []:
            h_string = None
        else:
            h_string = h_array[0]
        if w_array == []:
            w_string = None
        else:
            w_string = w_array[0]
        #################
        w_mm = self.unit2mm(w_string)
        h_mm = self.unit2mm(h_string)
        w_px = self.unit2px(w_string)
        h_px = self.unit2px(h_string)
        self.SVG_Size = [w_mm, h_mm, w_px, h_px]
                     
        if view_box_str!=None:
            view_box_list = view_box_str.split(' ')
            DXpix= float(view_box_list[0])
            DYpix= float(view_box_list[1])
            Wpix = float(view_box_list[2])
            Hpix = float(view_box_list[3])
            self.SVG_ViewBox = [DXpix, DYpix, Wpix, Hpix]
        else:
            SVG_ViewBox = None

        if h_mm==None or w_mm==None or self.SVG_ViewBox==None:
            line1  = "Cannot determine SVG size. Viewbox missing or Units not set."
            raise SVG_PXPI_EXCEPTION("%s" %(line1))
        
        scale_h = h_mm/Hpix
        scale_w = w_mm/Wpix
        Dx = DXpix * scale_w
        Dy = DYpix * scale_h
        
        if abs(1.0-scale_h/scale_w) > .01:
            line1 ="SVG Files with different scales in X and Y are not supported.\n"
            line2 ="In Inkscape (v0.92): 'File'-'Document Properties'"
            line3 ="on the 'Page' tab adjust 'Scale x:' in the 'Scale' section"
            raise Exception("%s\n%s\n%s" %(line1,line2,line3))
        
        for node in self.document.getroot().xpath('//svg:g', namespaces=inkex.NSS):
            if node.get(inkex.addNS('groupmode', 'inkscape')) == 'layer':
                layer = node.get(inkex.addNS('label', 'inkscape'))
                self.layernames.append(layer.lower())
                layer = layer.replace(' ', '_')
                if layer and not layer in self.layers:
                    self.layers.append(layer)

        self.groupmat = [[[scale_w,    0.0,  0.0-Dx],
                          [0.0  , -scale_h, h_mm+Dy]]]

        self.process_group(self.document.getroot())

        
        #################################################
        xmin= 0.0
        xmax=  w_mm 
        ymin= -h_mm 
        ymax= 0.0
        self.Make_PNG()
        
        self.Xsize=xmax-xmin
        self.Ysize=ymax-ymin
        Xcorner=xmin
        Ycorner=ymax
        for ii in range(len(self.lines)):
            self.lines[ii][0] = self.lines[ii][0]-Xcorner
            self.lines[ii][1] = self.lines[ii][1]-Ycorner
            self.lines[ii][2] = self.lines[ii][2]-Xcorner
            self.lines[ii][3] = self.lines[ii][3]-Ycorner

        self.cut_lines = []
        self.eng_lines = []
        for line in self.lines:
            ID=line[5]
            if (self.Cut_Type[ID]=="engrave"):
                self.eng_lines.append([line[0],line[1],line[2],line[3],line[6]])
            elif (self.Cut_Type[ID]=="cut"):
                self.cut_lines.append([line[0],line[1],line[2],line[3],line[6]])
            else:
                pass
                
if __name__ == '__main__':
    svg_reader =  SVG_READER()
    #svg_reader.parse("test.svg")
    #svg_reader.make_paths()
    tests=["100 mm ",".1 m ","4 in ","100 px ", "100  "]
    for line in tests:
        print(svg_reader.unit2mm(line),svg_reader.unit2px(line))
