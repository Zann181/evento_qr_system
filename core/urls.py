from django.urls import path
from . import views

app_name = 'core'

urlpatterns = [
    # General
    path('', views.dashboard, name='dashboard'),
    
    # Área de Entrada (Personal de entrada y admin)
    path('entrada/asistentes/', views.lista_asistentes, name='lista_asistentes'),
    path('entrada/asistentes/crear/', views.crear_asistente, name='crear_asistente'),
    path('entrada/asistentes/exportar/', views.exportar_excel, name='exportar_excel'),
    path('entrada/scanner/', views.scanner_qr, name='scanner_qr'),
    path('entrada/verificar-qr/', views.verificar_qr, name='verificar_qr'),
    
    # Área de Barra (Personal de barra y admin)
    path('barra/productos/', views.lista_productos, name='lista_productos'),
    path('barra/productos/crear/', views.crear_producto, name='crear_producto'),
    path('barra/productos/<int:pk>/ajustar/', views.ajustar_stock, name='ajustar_stock'),
    path('barra/pos/', views.pos_ventas, name='pos_ventas'),
    path('barra/procesar-venta/', views.procesar_venta, name='procesar_venta'),
    path('barra/buscar-cliente/', views.buscar_asistente_qr, name='buscar_cliente'),
    path('barra/movimientos/', views.movimientos_stock, name='movimientos_stock'),
    path('barra/ventas-dia/', views.ventas_del_dia, name='ventas_del_dia'),
]