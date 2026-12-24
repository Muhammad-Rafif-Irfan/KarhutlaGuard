The folder SpatialReference contains data on spatial simulation units (SimU) for Indonesia, version 0.1 (IND_SimU_v01): the spatial reference data on SimU geometry (grid / lattice) organized in separate GIS layers
(point and polygon features) covering Indonesia.

Content:
File name		Data type		Description
IND_SimU_v01.shp	ESRI Shape (polygon)	borders of SimU organized in a grid of regular square spatial elements with 5 arcmin spatial resolution, each polygon described by SimUID, Col_Row, XLON, and YLAT* 
IND_SimU_v01_cnt.shp	ESRI Shape (point)	centroid points of the SimU polygons organized in a lattice of points, each point described by SimUID, Col_Row, XLON, and YLAT* 

*)
Field			Data type	Description
SimUID			integer		identification number of the spatial simulation unit for running process-based models (SimU), each SimU defined as one grid cell/centroid of the grid cell of the 5 arcmin spatial resolution grid
Col_Row			short text	alternative identificator of the SimU, colum and row adress of the grid cell counted from the upper left corner of the global coverage 5 arcmin grid, can be used as a link to legacy dataset used with GLOBIOM model*
XLON			double		longitude (decimal degree), x-coordinate of the SimU centroid
YLAT			double		latitude (decimal degree), y-coordinate of the SimU centroid