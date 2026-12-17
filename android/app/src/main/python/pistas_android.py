"""Indicaciones breves del port para la pantalla y el nodo de accesibilidad."""

_IDIOMAS = ("en", "pt", "pl", "ru", "vi", "zh")
_PISTAS = {
    "menu": (
        "Swipe to move · Double tap to select · Two fingers down to go back · Three-finger tap for actions",
        "Deslize para mover · Toque duplo para escolher · Dois dedos para baixo para voltar · Toque com três dedos para ações",
        "Przesuń, aby przejść · Stuknij dwa razy, aby wybrać · Dwa palce w dół, aby wrócić · Stuknij trzema palcami, aby otworzyć akcje",
        "Смахните для перехода · Двойное касание для выбора · Два пальца вниз для возврата · Касание тремя пальцами для действий",
        "Vuốt để di chuyển · Chạm hai lần để chọn · Vuốt xuống bằng hai ngón để quay lại · Chạm ba ngón để mở tác vụ",
        "滑动移动 · 双击选择 · 双指下滑返回 · 三指轻触打开操作菜单",
    ),
    "ajuste": (
        "Swipe to move · Double tap to select · Swipe sideways with two fingers to adjust · Three fingers up for help",
        "Deslize para mover · Toque duplo para escolher · Dois dedos para os lados para ajustar · Três para cima para ajuda",
        "Przesuń, aby przejść · Stuknij dwa razy, aby wybrać · Dwa palce w bok, aby ustawić · Trzy w górę, aby uzyskać pomoc",
        "Смахните для перехода · Двойное касание для выбора · Два пальца вбок для изменения · Три вверх для справки",
        "Vuốt để di chuyển · Chạm hai lần để chọn · Vuốt ngang hai ngón để chỉnh · Vuốt lên ba ngón để mở trợ giúp",
        "滑动移动 · 双击选择 · 双指左右滑动调整 · 三指上滑查看帮助",
    ),
    "dialogo": (
        "Double tap or swipe right to advance · Left for previous · Two fingers down to skip",
        "Toque duplo ou direita para avançar · Esquerda para voltar · Dois dedos para baixo para pular",
        "Stuknij dwa razy lub w prawo, aby przejść dalej · W lewo, aby wrócić · Dwa palce w dół, aby pominąć",
        "Двойное касание или вправо для продолжения · Влево для возврата · Два пальца вниз для пропуска",
        "Chạm hai lần hoặc vuốt phải để tiếp tục · Trái để quay lại · Vuốt xuống hai ngón để bỏ qua",
        "双击或右滑继续 · 左滑返回上一句 · 双指下滑跳过",
    ),
    "texto": (
        "Double tap for keyboard · Down for suggestions · Up to accept · Two fingers down to cancel",
        "Toque duplo para teclado · Baixo para sugestões · Cima para aceitar · Dois dedos para baixo para cancelar",
        "Stuknij dwa razy, aby otworzyć klawiaturę · W dół propozycje · W górę zatwierdź · Dwa palce w dół anuluj",
        "Двойное касание для клавиатуры · Вниз подсказки · Вверх принять · Два пальца вниз отменить",
        "Chạm hai lần mở bàn phím · Vuốt xuống xem gợi ý · Vuốt lên xác nhận · Vuốt xuống hai ngón để hủy",
        "双击打开键盘 · 下滑查看建议 · 上滑确认 · 双指下滑取消",
    ),
    "mapa": (
        "Swipe to move cursor · Two fingers sideways for places · Double tap for GPS · Two fingers down to exit",
        "Deslize para mover o cursor · Dois dedos para os lados para locais · Toque duplo para GPS · Dois dedos para baixo para sair",
        "Przesuń kursor · Dwa palce w bok miejsca · Podwójne stuknięcie GPS · Dwa palce w dół wyjście",
        "Смахните для перемещения курсора · Два пальца вбок места · Двойное касание GPS · Два пальца вниз выход",
        "Vuốt để di chuyển con trỏ · Hai ngón ngang xem địa điểm · Chạm hai lần mở GPS · Hai ngón xuống để thoát",
        "滑动移动光标 · 双指横滑查看地点 · 双击打开 GPS · 双指下滑退出",
    ),
    "vuelo": (
        "Up or down for altitude · Sideways to turn · Two fingers right for pilot · Two fingers down for flight menu",
        "Cima e baixo para altitude · Lados para virar · Dois dedos à direita para piloto e para baixo para menu de voo",
        "Góra i dół wysokość · Na boki skręt · Dwa palce w prawo pilot, w dół menu lotu",
        "Вверх и вниз высота · В стороны поворот · Два пальца вправо пилот, вниз меню полёта",
        "Lên xuống chỉnh độ cao · Vuốt ngang để rẽ · Hai ngón sang phải chọn phi công, xuống mở trình đơn bay",
        "上下滑动调整高度 · 左右滑动转向 · 双指右滑选择飞行员 · 双指下滑打开飞行菜单",
    ),
    "pie": (
        "Hold or swipe to walk · Tap to stop · Double tap to enter · Three-finger tap for actions",
        "Segure ou deslize para andar · Toque para parar · Toque duplo para entrar · Três dedos para ações",
        "Przytrzymaj lub przesuń, aby iść · Stuknij, aby stanąć · Stuknij dwa razy, aby wejść · Trzy palce akcje",
        "Удерживайте или смахните для ходьбы · Касание для остановки · Двойное касание для входа · Три пальца действия",
        "Giữ hoặc vuốt để đi · Chạm để dừng · Chạm hai lần để vào · Chạm ba ngón để mở tác vụ",
        "按住或滑动行走 · 轻触停止 · 双击进入 · 三指轻触打开操作菜单",
    ),
    "niveles": ("Up or down for speed", "Cima e baixo para velocidade", "Góra i dół prędkość",
                "Вверх и вниз скорость", "Lên xuống chỉnh tốc độ", "上下滑动调速"),
    "pedal": ("Hold to accelerate · Down to brake", "Segure para acelerar · Baixo para frear",
              "Przytrzymaj gaz · W dół hamulec", "Удерживайте для разгона · Вниз тормоз",
              "Giữ để tăng tốc · Vuốt xuống để phanh", "按住加速 · 下滑刹车"),
    "coche": ("Tap for handbrake · Double tap to get out", "Toque para freio de mão · Toque duplo para sair",
              "Stuknij hamulec ręczny · Stuknij dwa razy, aby wysiąść", "Касание ручной тормоз · Двойное касание для выхода",
              "Chạm để kéo phanh tay · Chạm hai lần để xuống xe", "轻触拉手刹 · 双击下车"),
    "otra": ("Three-finger tap for actions · Three fingers up for help · Two fingers down to go back",
             "Toque com três dedos para ações · Três para cima para ajuda · Dois para baixo para voltar",
             "Stuknij trzema palcami, aby otworzyć akcje · Trzy w górę pomoc · Dwa w dół powrót",
             "Касание тремя пальцами для действий · Три вверх справка · Два вниз возврат",
             "Chạm ba ngón mở tác vụ · Vuốt lên ba ngón mở trợ giúp · Vuốt xuống hai ngón quay lại",
             "三指轻触打开操作菜单 · 三指上滑查看帮助 · 双指下滑返回"),
}


def pista(idioma, contexto, ajustable, modo, original):
    if idioma not in _IDIOMAS:
        return original
    indice = _IDIOMAS.index(idioma)
    if contexto == "coche":
        control = "niveles" if modo == "niveles" else "pedal"
        return _PISTAS[control][indice] + " · " + _PISTAS["coche"][indice]
    clave = "ajuste" if contexto == "menu" and ajustable else contexto
    return _PISTAS.get(clave, _PISTAS["otra"])[indice]
