#include <iostream>
#include <string>
using namespace std;

/*
    Тестовая программа для проверки препроцессора.
    Здесь есть переменные, условия, циклы и функции.
*/

int calculate_total(int price, int count) {
    int total = price * count; // вычисляем общую стоимость
    return total;
}

bool is_discount_available(int total) {
    return total > 1000; // скидка доступна при сумме больше 1000
}

int main() {
    int price = 250;
    int count = 6;
    int total = 0;
    int bonus = 0;
    string status = "order // not a comment";

    total = calculate_total(price, count);

    if (is_discount_available(total) && count > 3) {
        bonus = 100;
        cout << "Discount available" << endl;
    } else {
        cout << "Discount not available" << endl;
    }

    for (int i = 0; i < count; i++) {
        cout << "Item number: " << i + 1 << endl;
    }

    while (bonus > 0) {
        cout << "Bonus value: " << bonus << endl;
        bonus = bonus - 50;
    }

    cout << "Status: " << status << endl;
    cout << "Total: " << total << endl;

    return 0;
}
