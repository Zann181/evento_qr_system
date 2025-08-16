import json
from datetime import datetime, timedelta
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.db.models import Q, F, Sum
from openpyxl import Workbook
from .models import Asistente, Categoria, Producto, MovimientoStock, VentaBarra, PerfilUsuario
from .decorators import solo_entrada, solo_barra, entrada_o_admin, barra_o_admin, ajax_login_required

# ===== VISTAS GENERALES =====

@login_required
def dashboard(request):
    try:
        perfil = request.user.perfilusuario
        rol = perfil.rol
    except:
        messages.error(request, 'Usuario sin rol asignado. Contacta al administrador.')
        return redirect('admin:index')
    
    # Datos base comunes
    total_asistentes = Asistente.objects.count()
    asistentes_ingresados = Asistente.objects.filter(ha_ingresado=True).count()
    
    # Redirigir a dashboard específico según rol
    if rol == 'entrada':
        return dashboard_entrada(request, total_asistentes, asistentes_ingresados)
    elif rol == 'barra':
        return dashboard_barra(request, total_asistentes, asistentes_ingresados)
    elif rol == 'admin':
        return dashboard_admin(request, total_asistentes, asistentes_ingresados)
    else:
        messages.error(request, 'Rol no reconocido.')
        return redirect('admin:index')

def dashboard_entrada(request, total_asistentes, asistentes_ingresados):
    """Dashboard específico para personal de entrada"""
    hoy = datetime.now().date()
    
    # Estadísticas específicas para entrada
    mis_verificaciones = Asistente.objects.filter(
        usuario_entrada=request.user,
        ha_ingresado=True,
        fecha_ingreso__date=hoy
    ).count()
    
    pendientes_hoy = Asistente.objects.filter(ha_ingresado=False).count()
    
    # Últimos ingresos verificados por este usuario (últimos 10)
    ultimos_ingresos = Asistente.objects.filter(
        usuario_entrada=request.user,
        ha_ingresado=True,
        fecha_ingreso__date=hoy
    ).order_by('-fecha_ingreso')[:10]
    
    context = {
        'rol_usuario': 'entrada',
        'total_asistentes': total_asistentes,
        'asistentes_ingresados': asistentes_ingresados,
        'mis_verificaciones': mis_verificaciones,
        'pendientes_hoy': pendientes_hoy,
        'ultimos_ingresos': ultimos_ingresos,
    }
    
    return render(request, 'core/dashboard_entrada.html', context)

def dashboard_barra(request, total_asistentes, asistentes_ingresados):
    """Dashboard específico para personal de barra"""
    hoy = datetime.now().date()
    
    # Estadísticas específicas para barra
    mis_ventas_hoy = VentaBarra.objects.filter(
        vendedor=request.user,
        fecha__date=hoy
    ).count()
    
    # Total vendido hoy por este usuario
    total_ventas_hoy = VentaBarra.objects.filter(
        vendedor=request.user,
        fecha__date=hoy
    ).aggregate(total=Sum('total'))['total'] or 0
    
    # Productos
    total_productos = Producto.objects.filter(activo=True).count()
    productos_bajo_stock = Producto.objects.filter(
        stock__lte=F('stock_minimo'), activo=True
    ).count()
    
    # Productos disponibles (con stock > 0)
    productos_disponibles = Producto.objects.filter(activo=True, stock__gt=0).count()
    
    # Productos críticos para mostrar en alerta
    productos_criticos = Producto.objects.filter(
        stock__lte=F('stock_minimo'), activo=True
    )[:5]  # Solo los primeros 5 para no sobrecargar
    
    context = {
        'rol_usuario': 'barra',
        'total_asistentes': total_asistentes,
        'asistentes_ingresados': asistentes_ingresados,
        'mis_ventas_hoy': mis_ventas_hoy,
        'total_ventas_hoy': total_ventas_hoy,
        'total_productos': total_productos,
        'productos_bajo_stock': productos_bajo_stock,
        'productos_disponibles': productos_disponibles,
        'productos_criticos': productos_criticos,
    }
    
    return render(request, 'core/dashboard_barra.html', context)

def dashboard_admin(request, total_asistentes, asistentes_ingresados):
    """Dashboard específico para administradores"""
    hoy = datetime.now().date()
    
    # Estadísticas generales
    total_productos = Producto.objects.filter(activo=True).count()
    productos_bajo_stock = Producto.objects.filter(
        stock__lte=F('stock_minimo'), activo=True
    ).count()
    
    # Ventas del día
    ventas_hoy = VentaBarra.objects.filter(fecha__date=hoy).count()
    total_vendido_hoy = VentaBarra.objects.filter(
        fecha__date=hoy
    ).aggregate(total=Sum('total'))['total'] or 0
    
    # Verificaciones del día
    verificaciones_hoy = Asistente.objects.filter(
        ha_ingresado=True,
        fecha_ingreso__date=hoy
    ).count()
    
    context = {
        'rol_usuario': 'admin',
        'total_asistentes': total_asistentes,
        'asistentes_ingresados': asistentes_ingresados,
        'total_productos': total_productos,
        'productos_bajo_stock': productos_bajo_stock,
        'ventas_hoy': ventas_hoy,
        'total_vendido_hoy': total_vendido_hoy,
        'verificaciones_hoy': verificaciones_hoy,
    }
    
    return render(request, 'core/dashboard.html', context)

# ===== VISTAS DE ENTRADA (Solo personal de entrada) =====

@entrada_o_admin
def lista_asistentes(request):
    asistentes = Asistente.objects.all().order_by('-fecha_registro')
    categorias = Categoria.objects.all()
    
    # Filtros
    buscar = request.GET.get('buscar')
    if buscar:
        asistentes = asistentes.filter(
            Q(nombre__icontains=buscar) |
            Q(cc__icontains=buscar) |
            Q(correo__icontains=buscar)
        )
    
    categoria_filtro = request.GET.get('categoria')
    if categoria_filtro:
        asistentes = asistentes.filter(categoria__nombre=categoria_filtro)
    
    estado = request.GET.get('estado')
    if estado == 'ingresados':
        asistentes = asistentes.filter(ha_ingresado=True)
    elif estado == 'pendientes':
        asistentes = asistentes.filter(ha_ingresado=False)
    
    context = {
        'asistentes': asistentes,
        'categorias': categorias,
        'total': asistentes.count(),
        'ingresados': asistentes.filter(ha_ingresado=True).count(),
    }
    return render(request, 'core/entrada/asistentes_lista.html', context)

@entrada_o_admin
def crear_asistente(request):
    if request.method == 'POST':
        try:
            # Verificar si ya existe un asistente con esa cédula
            cc = request.POST.get('cc', '').strip()
            if Asistente.objects.filter(cc=cc).exists():
                messages.error(request, f'Ya existe un asistente con cédula {cc}')
                categorias = Categoria.objects.all()
                return render(request, 'core/entrada/asistente_form.html', {'categorias': categorias})
            
            asistente = Asistente(
                nombre=request.POST['nombre'].strip(),
                cc=cc,
                numero=request.POST['numero'].strip(),
                correo=request.POST['correo'].strip(),
                categoria_id=request.POST['categoria'],
                creado_por=request.user
            )
            asistente.save()
            messages.success(request, f'Asistente {asistente.nombre} creado exitosamente. QR generado automáticamente.')
            return redirect('core:lista_asistentes')
        except Exception as e:
            messages.error(request, f'Error al crear asistente: {e}')
    
    categorias = Categoria.objects.all()
    return render(request, 'core/entrada/asistente_form.html', {'categorias': categorias})

@solo_entrada
def scanner_qr(request):
    # Estadísticas para el template
    context = {
        'mis_verificaciones': Asistente.objects.filter(
            usuario_entrada=request.user,
            ha_ingresado=True,
            fecha_ingreso__date=datetime.now().date()
        ).count(),
        'ingresados': Asistente.objects.filter(ha_ingresado=True).count(),
        'pendientes': Asistente.objects.filter(ha_ingresado=False).count(),
    }
    return render(request, 'core/entrada/scanner.html', context)

@require_http_methods(["POST"])
@ajax_login_required
@solo_entrada
def verificar_qr(request):
    try:
        # Verificar que el contenido sea JSON
        if request.content_type != 'application/json':
            return JsonResponse({
                'success': False,
                'message': 'Tipo de contenido inválido'
            }, status=400)
        
        data = json.loads(request.body)
        codigo = data.get('codigo', '').strip()
        
        if not codigo:
            return JsonResponse({
                'success': False,
                'message': 'Código QR vacío'
            })
        
        # Buscar asistente por código QR
        try:
            asistente = Asistente.objects.get(codigo_qr=codigo)
        except Asistente.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': 'Código QR inválido o asistente no encontrado'
            })
        
        # Verificar si ya ingresó
        if asistente.ha_ingresado:
            return JsonResponse({
                'success': False,
                'message': 'Ya ingresó anteriormente',
                'asistente': {
                    'nombre': asistente.nombre,
                    'fecha_ingreso': asistente.fecha_ingreso.strftime('%Y-%m-%d %H:%M') if asistente.fecha_ingreso else '',
                    'verificado_por': asistente.usuario_entrada.username if asistente.usuario_entrada else 'N/A'
                }
            })
        
        # Marcar como ingresado
        asistente.ha_ingresado = True
        asistente.fecha_ingreso = datetime.now()
        asistente.usuario_entrada = request.user
        asistente.save()
        
        return JsonResponse({
            'success': True,
            'message': 'Acceso permitido',
            'asistente': {
                'nombre': asistente.nombre,
                'cc': asistente.cc,
                'categoria': asistente.categoria.nombre,
                'consumos': asistente.consumos_disponibles
            }
        })
        
    except json.JSONDecodeError:
        return JsonResponse({
            'success': False,
            'message': 'Datos JSON inválidos'
        }, status=400)
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error interno: {str(e)}'
        }, status=500)

@entrada_o_admin
def exportar_excel(request):
    wb = Workbook()
    ws = wb.active
    ws.title = "Asistentes"
    
    # Headers
    ws.append([
        'Nombre', 'CC', 'Número', 'Correo', 'Categoría', 'Consumos Disponibles',
        'Ha Ingresado', 'Fecha Ingreso', 'Verificado Por', 'Creado Por', 'Fecha Registro'
    ])
    
    # Datos
    for a in Asistente.objects.all().order_by('nombre'):
        ws.append([
            a.nombre,
            a.cc,
            a.numero,
            a.correo,
            a.categoria.nombre,
            a.consumos_disponibles,
            'Sí' if a.ha_ingresado else 'No',
            a.fecha_ingreso.strftime('%Y-%m-%d %H:%M') if a.fecha_ingreso else '',
            a.usuario_entrada.username if a.usuario_entrada else '',
            a.creado_por.username if a.creado_por else '',
            a.fecha_registro.strftime('%Y-%m-%d %H:%M') if a.fecha_registro else ''
        ])
    
    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename=asistentes_{datetime.now().strftime("%Y%m%d_%H%M")}.xlsx'
    wb.save(response)
    return response

# ===== VISTAS DE BARRA (Solo personal de barra) =====

@barra_o_admin
def lista_productos(request):
    productos = Producto.objects.filter(activo=True).order_by('nombre')
    
    buscar = request.GET.get('buscar')
    if buscar:
        productos = productos.filter(nombre__icontains=buscar)
    
    stock_bajo = request.GET.get('stock_bajo')
    if stock_bajo:
        productos = productos.filter(stock__lte=F('stock_minimo'))
    
    context = {
        'productos': productos,
        'productos_bajo_stock': productos.filter(stock__lte=F('stock_minimo')).count()
    }
    return render(request, 'core/barra/productos_lista.html', context)

@barra_o_admin
def crear_producto(request):
    if request.method == 'POST':
        try:
            producto = Producto(
                nombre=request.POST['nombre'].strip(),
                descripcion=request.POST.get('descripcion', '').strip(),
                precio=float(request.POST['precio']),
                stock=int(request.POST['stock']),
                stock_minimo=int(request.POST.get('stock_minimo', 5)),
                creado_por=request.user
            )
            producto.save()
            
            # Crear movimiento de stock inicial si es mayor a 0
            if producto.stock > 0:
                MovimientoStock.objects.create(
                    producto=producto,
                    tipo='entrada',
                    cantidad=producto.stock,
                    observacion='Stock inicial',
                    usuario=request.user
                )
            
            messages.success(request, f'Producto {producto.nombre} creado exitosamente')
            return redirect('core:lista_productos')
        except Exception as e:
            messages.error(request, f'Error al crear producto: {e}')
    
    return render(request, 'core/barra/producto_form.html')

@barra_o_admin
def pos_ventas(request):
    productos = Producto.objects.filter(activo=True, stock__gt=0).order_by('nombre')
    
    context = {
        'productos': productos,
    }
    return render(request, 'core/barra/pos.html', context)

@require_http_methods(["POST"])
@ajax_login_required
@solo_barra
def procesar_venta(request):
    try:
        # Verificar que el contenido sea JSON
        if request.content_type != 'application/json':
            return JsonResponse({
                'success': False,
                'message': 'Tipo de contenido inválido'
            }, status=400)
        
        data = json.loads(request.body)
        producto_id = data.get('producto_id')
        cantidad = int(data.get('cantidad', 1))
        asistente_cc = data.get('asistente_cc')
        usa_consumo = data.get('usa_consumo', False)
        
        # Validaciones básicas
        if not producto_id or cantidad <= 0:
            return JsonResponse({
                'success': False,
                'message': 'Datos de venta inválidos'
            })
        
        # Buscar producto
        try:
            producto = Producto.objects.get(pk=producto_id, activo=True)
        except Producto.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': 'Producto no encontrado'
            })
        
        # Verificar stock
        if producto.stock < cantidad:
            return JsonResponse({
                'success': False,
                'message': f'Stock insuficiente. Disponible: {producto.stock}'
            })
        
        # Buscar asistente si se proporcionó
        asistente = None
        if asistente_cc:
            try:
                asistente = Asistente.objects.get(cc=asistente_cc)
                
                # Verificar que haya ingresado
                if not asistente.ha_ingresado:
                    return JsonResponse({
                        'success': False,
                        'message': 'El asistente aún no ha ingresado al evento'
                    })
                
                # Verificar consumos si usa consumo incluido
                if usa_consumo and asistente.consumos_disponibles < cantidad:
                    return JsonResponse({
                        'success': False,
                        'message': f'Consumos insuficientes. Disponibles: {asistente.consumos_disponibles}'
                    })
                    
            except Asistente.DoesNotExist:
                return JsonResponse({
                    'success': False,
                    'message': 'Asistente no encontrado'
                })
        
        # Crear venta
        venta = VentaBarra.objects.create(
            asistente=asistente,
            producto=producto,
            cantidad=cantidad,
            precio_unitario=producto.precio,
            usa_consumo_incluido=usa_consumo,
            vendedor=request.user
        )
        
        return JsonResponse({
            'success': True,
            'message': f'Venta procesada exitosamente',
            'venta': {
                'id': venta.pk,
                'total': float(venta.total),
                'producto': producto.nombre,
                'cantidad': cantidad
            }
        })
        
    except json.JSONDecodeError:
        return JsonResponse({
            'success': False,
            'message': 'Datos JSON inválidos'
        }, status=400)
    except ValueError as e:
        return JsonResponse({
            'success': False,
            'message': f'Datos numéricos inválidos: {e}'
        }, status=400)
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error interno: {str(e)}'
        }, status=500)

@require_http_methods(["POST"])
@ajax_login_required
@solo_barra
def buscar_asistente_qr(request):
    try:
        # Verificar que el contenido sea JSON
        if request.content_type != 'application/json':
            return JsonResponse({
                'success': False,
                'message': 'Tipo de contenido inválido'
            }, status=400)
        
        data = json.loads(request.body)
        codigo_qr = data.get('codigo_qr', '').strip()
        
        if not codigo_qr:
            return JsonResponse({
                'success': False,
                'message': 'Código QR vacío'
            })
        
        # Buscar asistente
        try:
            asistente = Asistente.objects.get(codigo_qr=codigo_qr)
        except Asistente.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': 'Código QR no válido'
            })
        
        # Verificar que haya ingresado
        if not asistente.ha_ingresado:
            return JsonResponse({
                'success': False,
                'message': 'El asistente aún no ha ingresado al evento'
            })
        
        return JsonResponse({
            'success': True,
            'asistente': {
                'cc': asistente.cc,
                'nombre': asistente.nombre,
                'categoria': asistente.categoria.nombre,
                'consumos_disponibles': asistente.consumos_disponibles
            }
        })
        
    except json.JSONDecodeError:
        return JsonResponse({
            'success': False,
            'message': 'Datos JSON inválidos'
        }, status=400)
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error interno: {str(e)}'
        }, status=500)

@barra_o_admin
def movimientos_stock(request):
    movimientos = MovimientoStock.objects.all().order_by('-fecha')[:100]
    productos = Producto.objects.filter(activo=True).order_by('nombre')
    
    if request.method == 'POST':
        try:
            MovimientoStock.objects.create(
                producto_id=request.POST['producto'],
                tipo=request.POST['tipo'],
                cantidad=int(request.POST['cantidad']),
                observacion=request.POST.get('observacion', ''),
                usuario=request.user
            )
            messages.success(request, 'Movimiento registrado exitosamente')
            return redirect('core:movimientos_stock')
        except Exception as e:
            messages.error(request, f'Error: {e}')
    
    context = {
        'movimientos': movimientos,
        'productos': productos
    }
    return render(request, 'core/barra/movimientos_stock.html', context)

@barra_o_admin
def ajustar_stock(request, pk):
    producto = get_object_or_404(Producto, pk=pk, activo=True)
    
    if request.method == 'POST':
        try:
            nuevo_stock = int(request.POST['nuevo_stock'])
            observacion = request.POST.get('observacion', '').strip()
            
            # Crear movimiento
            MovimientoStock.objects.create(
                producto=producto,
                tipo='ajuste',
                cantidad=nuevo_stock,
                observacion=f'Ajuste de stock: {observacion}' if observacion else 'Ajuste de stock',
                usuario=request.user
            )
            
            messages.success(request, f'Stock ajustado para {producto.nombre}')
            return redirect('core:lista_productos')
        except Exception as e:
            messages.error(request, f'Error: {e}')
    
    return render(request, 'core/barra/ajustar_stock.html', {'producto': producto})

@barra_o_admin
def ventas_del_dia(request):
    hoy = datetime.now().date()
    ventas = VentaBarra.objects.filter(fecha__date=hoy)
    
    # Si es personal de barra, solo sus ventas
    try:
        if request.user.perfilusuario.rol == 'barra':
            ventas = ventas.filter(vendedor=request.user)
    except:
        pass
    
    total_ventas_valor = sum(v.total for v in ventas)
    total_productos_vendidos = sum(v.cantidad for v in ventas)
    
    context = {
        'ventas': ventas,
        'total_ventas': total_ventas_valor,
        'total_productos': total_productos_vendidos,
        'fecha': hoy,
        'numero_ventas': ventas.count()
    }
    return render(request, 'core/barra/ventas_del_dia.html', context)