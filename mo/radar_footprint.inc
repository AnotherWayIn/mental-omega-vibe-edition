// SPDX-License-Identifier: GPL-3.0-or-later
extern int MO_RadarShape(BuildingTypeClass const *);
    int key=MO_RadarShape(btype);
    if (key<0 || key>=79) return Foundation[btype->Size];
    static FOUNDATION_LIST shapes[79];
    static double scale[79]={};
    FOUNDATION_LIST &list=shapes[key];
    if (list.Count() && scale[key]==ZoomFactor) return list;
    list.Clear();
    scale[key]=ZoomFactor;
    int w=btype->Width(), h=btype->Height(false);
    int zw=MAX(w==1?1:2,int(w*ZoomFactor+0.5));
    int zh=MAX(h==1?1:2,int(h*ZoomFactor+0.5));
    for (int y=0;y<zh;++y) {
        for (int x=0;x<zw;++x) {
            int col=(2*x+1)*w/(2*zw), row=(2*y+1)*h/(2*zh);
            Cell const *p=btype->OccupyList;
            while (*p!=REFRESH_EOL && (p->X!=col || p->Y!=row)) ++p;
            if (*p!=REFRESH_EOL) {
                list.Add(Point2D(x-y,x+y));
                if (x+1<zw && y+1<zh) list.Add(Point2D(x-y,x+y+1));
            }
        }
    }
    return list;
