document.addEventListener('DOMContentLoaded', function() {
    // Counter functionality
    const counter = document.getElementById("counter");
    let count = 0;

    counter.addEventListener("click", () => {
        if (count === 1) {
            alert("Counter is already at maximum value.");
        } else {
            count++;
            counter.textContent = count;
        }
    });

    // Todo list functionality
    const todoList = document.getElementById("todo-list");
    let todos = [];

    function addTodo(todoText) {
        const li = document.createElement("li");
        li.textContent = todoText;

        const removeButton = document.createElement("button");
        removeButton.textContent = "Remove";
        removeButton.addEventListener("click", () => {
            todos.splice(todos.indexOf(li), 1);
            localStorage.setItem('todos', JSON.stringify(todos));
        });

        li.appendChild(removeButton);

        todoList.appendChild(li);
    }

    function getTodos() {
        if (localStorage.getItem('todos')) {
            todos = JSON.parse(localStorage.getItem('todos'));
        } else {
            todos = [];
        }
    }

    // Real-time clock
    const realTimeClock = document.getElementById("real-time-clock");
    setInterval(() => {
        realTimeClock.textContent = new Date().toLocaleTimeString();
    }, 1000);

    getTodos();

    addTodo("Learn JavaScript");

    if (todos.length > 0) {
        todos.forEach(todo => {
            addTodo(todo);
        });
    }
});